# Fleet dashboard numbers and the fleet-wide re-analysis job. Views are read-only; the job re-assesses every engine in the background.
# Progress is saved after each engine, and the dashboard polls it while the job runs.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `logging` records problems that stop a fleet run.
import logging

# Time and identifier helpers: a new unique id, and the current time as text.
from ..clock import new_id, now_iso
# The database object, used to group the writes in one transaction.
from ..db.database import Database
# The per-engine outcome statuses, and the rule that says whether an assessment is current.
from ..domain.batches import EngineResultStatus, assessment_state
# The risk-level texts, the trigger text for fleet runs, and the risk-level enum.
from ..domain.enums import RISK_VALUES, TRIGGER_FLEET, RiskLevel
# The error for a refused start, and the function that gives a safe message from any error.
from ..errors import Conflict, public_message
# The repositories for jobs, assessments, the audit trail, batches and engines.
from ..repositories.analyses import AnalysisJobRepository, AnalysisRepository
# The audit trail repository.
from ..repositories.audit import AuditRepository
# The batch repository: reads batches for the dashboard.
from ..repositories.batches import BatchRepository
# The engine repository: lists engines.
from ..repositories.engines import EngineRepository
# The alert service (sends the summary), the analysis service (does the work), and the job gate and task runner.
from .alert_service import AlertService
# The analysis service: does the per-engine work.
from .analysis_service import AnalysisService
# The job gate and the task runner contract.
from .processing import ProcessingGate, TaskRunner

# A logger for this module.
log = logging.getLogger(__name__)
# Stored on a run that was cut off by a restart.
INTERRUPTED = "The fleet analysis was interrupted by a server restart. Engines analysed before that keep their results."


# The fleet service. Created once by container.py.
class FleetService:
    # Receives everything the views and the job need.
    def __init__(self, db: Database, engines: EngineRepository, analyses: AnalysisRepository,
                 batches: BatchRepository, jobs: AnalysisJobRepository, analysis: AnalysisService,
                 alerts: AlertService, audit: AuditRepository, gate: ProcessingGate, tasks: TaskRunner):
        # Keep the database and the repositories for the views.
        self._db, self._engines, self._analyses, self._batches, self._jobs = db, engines, analyses, batches, jobs
        # Keep the services, the audit trail, the job gate and the task runner.
        self._analysis, self._alerts, self._audit, self._gate, self._tasks = analysis, alerts, audit, gate, tasks

    # ------------------------------------------------------------------ views
    # One entry per engine: the engine, its latest assessment, and the latest data it received.
    def fleet(self) -> list[dict]:
        """Every engine with its latest successful analysis and the latest data received for it."""
        # Two lookups, joined in Python by engine id.
        latest = self._analyses.latest_for_all_engines()
        # The newest batch that brought data to each engine.
        received = self._batches.latest_data_by_engine()
        # Build one entry per engine, in the order the engine list returns them.
        return [{"engine": e, "analysis": latest.get(e["id"]), "latest_data": received.get(e["id"])}
                for e in self._engines.list_all()]

    # Engine id -> its latest risk level.
    def latest_risks(self) -> dict[str, str]:
        """engine id -> risk level of its most recent analysis."""
        # Keep only the risk text of each engine's newest assessment.
        return {engine_id: row["risk"] for engine_id, row in self._analyses.latest_for_all_engines().items()}

    # The totals shown on the dashboard.
    def summary(self) -> dict:
        """Dashboard totals (counts per risk, unassessed and outdated engines, batch counts, latest batch)."""
        # Every engine with its assessment and its newest data.
        rows = self.fleet()
        # Start every risk level at zero.
        counts = {level: 0 for level in RISK_VALUES}
        # The assessment state ("none", "current" or "outdated") of each engine.
        states = [assessment_state(r["analysis"], r["latest_data"]) for r in rows]
        # Count the risk levels of the engines that have an assessment.
        for row in rows:
            # Only engines with an assessment have a risk to count.
            if row["analysis"]:
                # Add one to the count for that risk level.
                counts[row["analysis"]["risk"]] += 1
        # Return the dashboard numbers.
        return {"total": len(rows), "counts": counts, "unanalyzed": states.count("none"),
                "outdated": states.count("outdated"), "assessments": self._analyses.count(),
                "batches": self._batches.count(), "imported_batches": self._batches.imported_count(),
                "latest_batch": self._batches.latest()}

    # The most urgent engines: Critical and High, most severe first, then fewest cycles left.
    def attention(self, limit: int = 10) -> list[dict]:
        """Critical and High engines, most severe first and, within a level, fewest remaining cycles first."""
        # Keep only the engines whose newest assessment is Critical or High.
        urgent = [r for r in self.fleet() if r["analysis"] and r["analysis"]["risk"] in ("Critical", "High")]
        # Sort: higher rank first (the minus sign), then lower RUL first, then the id so the order is stable.
        urgent.sort(key=lambda r: (-RiskLevel(r["analysis"]["risk"]).rank, r["analysis"]["rul"], r["engine"]["id"]))
        # Return at most `limit` engines.
        return urgent[:limit]

    # ------------------------------------------------------------------ fleet re-analysis job
    # The most recent fleet run, for the progress banner.
    def latest_job(self) -> dict | None:
        # Read the newest run record, or None when none has run.
        return self._jobs.latest()

    # Starts a fleet re-analysis in the background.
    def start_job(self, user: dict) -> dict:
        """Start re-assessing every engine in the background; returns the new job record immediately."""
        # The list of every engine id to re-analyse.
        engine_ids = self._engines.ids()
        # Nothing to analyse yet.
        if not engine_ids:
            # Explain that a batch must be uploaded first.
            raise Conflict("There are no engines to analyse yet. Upload a sensor-data batch first.")
        # The new run's record.
        job = {"id": new_id(), "requested_by": user["id"], "requested_by_name": user["name"],
               "started_at": now_iso(), "total": len(engine_ids)}
        # The check and the insert happen in one transaction, so two clicks cannot start two runs.
        with self._db.transaction():
            # Refuse if a batch or another fleet run is still going.
            self._gate.ensure_idle()
            # Store the new run in the "running" state.
            self._jobs.insert(job)
            # Audit the start, with the number of engines.
            self._audit.record("fleet_analysis.started", user, "analysis_job", job["id"], {"engines": len(engine_ids)})
        # Run the work in the background. The lambda passes the arguments when the runner calls it.
        self._tasks.submit(f"fleet-analysis-{job['id'][:8]}", lambda: self._run(job["id"], engine_ids, user))
        # Return the stored run record straight away.
        return self._jobs.get(job["id"])

    # At start-up: a run left "running" by a restart is marked failed.
    def recover_interrupted(self) -> None:
        """At start-up: a run left 'running' by a restart is marked failed (finished engines keep their results)."""
        # Mark every run still marked running as failed, with the interruption message.
        self._jobs.fail_running(INTERRUPTED, now_iso())

    # The background work: analyse all engines, count progress, finish the run, and send the summary.
    def _run(self, job_id: str, engine_ids: list[str], user: dict) -> None:
        """The background part: analyse all engines, count progress, finish the job, send the summary."""
        # Called once per engine: adds that engine's outcome to the run's counters.
        def record(outcome) -> None:
            # Count the engine as failed when its status is FAILED.
            self._jobs.record_outcome(job_id, failed=outcome.status is EngineResultStatus.FAILED)

        # Analyse every engine; the callback counts progress after each one.
        try:
            # Analyse every engine in the list; the callback counts progress after each one.
            summary = self._analysis.analyze_engines(engine_ids, user, trigger=TRIGGER_FLEET, on_outcome=record)
        # An unexpected error stops the run: mark it failed and warn the administrators.
        except Exception as exc:
            # Write the full traceback to the log.
            log.exception("Fleet analysis stopped")
            # Mark the run failed with a safe message.
            self._jobs.finish(job_id, "failed", now_iso(), public_message(exc))
            # Raise a high-severity system alert for the administrators.
            self._alerts.raise_system_alert("High", f"The fleet analysis stopped: {public_message(exc)}")
            # Stop here.
            return
        # Every engine failed: the run as a whole failed.
        if summary.failed and not summary.analyzed:
            # Mark the run failed and keep the first reason.
            self._jobs.finish(job_id, "failed", now_iso(), f"No engine could be analysed. {summary.first_error}")
        # Otherwise the run finished, even when some engines failed.
        else:
            # Mark the run completed.
            self._jobs.finish(job_id, "completed", now_iso())
        # Send one summary notification for the run.
        self._alerts.notify_run_summary("Fleet analysis finished.", summary)
