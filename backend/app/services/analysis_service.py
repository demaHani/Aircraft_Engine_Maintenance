# Runs the AI engine on an engine's stored history, applies the business rules, and saves the assessment. This is where data becomes an assessment.
# Each engine's analysis and its alerts are committed together, so a failure never leaves half a result or replaces the last good assessment.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `logging` writes warnings and errors to the log.
import logging
# `Callable` is the type hint for a function value.
from typing import Callable

# The text writer, the factor builder, and the built-in narrator (the template wording).
from ..ai.explanation import TemplateNarrator, build_factors, narration_context, wording_fields
# The model output shape, and the runner contract.
from ..ai.types import ModelOutput, ModelRunner
# Time and identifier helpers: a new unique id, and the current time as text.
from ..clock import new_id, now_iso
# The settings object (minimum number of cycles, and so on).
from ..config import Settings
# The database object, used for transactions.
from ..db.database import Database
# The per-engine outcome statuses.
from ..domain.batches import EngineResultStatus
# The trigger text for a single manual re-run.
from ..domain.enums import TRIGGER_MANUAL
# The fixed action for a risk level.
from ..domain.recommendations import tier_for
# The default thresholds, the thresholds class, the risk classifier, and the Health Score formula.
from ..domain.scoring import DEFAULT_THRESHOLDS, RiskThresholds, classify_risk, health_score
# The errors: the AI failed, too little data, or the engine is missing.
from ..errors import AnalysisUnavailable, InsufficientData, NotFound
# The repositories for assessments, the audit trail, batches and engines.
from ..repositories.analyses import AnalysisRepository
# The audit trail repository.
from ..repositories.audit import AuditRepository
# The batch repository: reads which batch supplied the newest data.
from ..repositories.batches import BatchRepository
# The engine repository: reads engines and their history.
from ..repositories.engines import EngineRepository
# The alert service (raises alerts and e-mails them), and the outcome records.
from .alert_service import AlertService
# The run summary: totals for a batch or fleet run.
from .outcomes import EngineOutcome, RunSummary

# A logger for this module.
log = logging.getLogger(__name__)
# How many engines are sent to the AI in one model call during bulk runs.
CHUNK_SIZE = 100  # engines per model call in bulk runs

# The type of the optional callback that receives each engine's outcome.
OutcomeHandler = Callable[[EngineOutcome], None]


# The analysis service. Created once by container.py.
class AnalysisService:
    # Receives everything it needs; the thresholds default to the standard values.
    def __init__(self, db: Database, engines: EngineRepository, analyses: AnalysisRepository,
                 batches: BatchRepository, runner: ModelRunner, alerts: AlertService,
                 audit: AuditRepository, settings: Settings, thresholds: RiskThresholds = DEFAULT_THRESHOLDS):
        # Keep the database and the repositories on the object.
        self._db, self._engines, self._analyses, self._batches = db, engines, analyses, batches
        # Keep the AI runner and the alert service.
        self._runner, self._alerts = runner, alerts
        # Keep the audit trail, the settings, and the risk thresholds.
        self._audit, self._s, self._thresholds = audit, settings, thresholds
        # The built-in wording writer: always available, and it never calls the internet.
        self._narrator = TemplateNarrator()

    # ------------------------------------------------------------------ one engine, on request
    # Re-runs the analysis of one engine when someone asks for it.
    def analyze_engine(self, engine_id: str, user: dict) -> dict:
        """Re-run the analysis of one engine on its complete stored history."""
        # The engine must exist.
        engine = self._engines.get(engine_id)
        # Not found: refuse with 404.
        if engine is None:
            # The engine does not exist: refuse with 404.
            raise NotFound("Engine not found.")
        # Count the stored cycles; a missing engine counts as 0.
        cycles = self._engines.reading_counts([engine_id]).get(engine_id, 0)
        # Too few cycles: refuse with a clear message.
        if cycles < self._s.min_cycles_for_analysis:
            # Too few recorded cycles: refuse with a clear message.
            raise InsufficientData(self.insufficient_message(engine_id, cycles))
        # Try to run the AI on this engine.
        try:
            # Run the AI for this one engine; [engine_id] picks its output from the dictionary.
            output = self._run_model([engine_id])[engine_id]
        # The AI could not run: record the failure, then pass the error on to the caller.
        except AnalysisUnavailable as exc:
            # Record the failure in the audit trail and raise an alert.
            self._report_failure(engine_id, exc.message, user)
            # Re-raise the same error so the caller answers with 503.
            raise
        # The newest batch that supplied data to this engine (None for old data).
        latest_data = self._batches.latest_data_by_engine([engine_id]).get(engine_id)
        # Build the complete analysis row, with the rules and the wording.
        record = self._assemble(output, engine, TRIGGER_MANUAL, user, latest_data)
        # Save it and its alerts, and write the audit record, all together.
        with self._db.transaction():
            # Store the analysis and evaluate the alert rules.
            created = self._save(record)
            # Audit the run with its risk level.
            self._audit.record("analysis.run", user, "engine", engine_id, {"analysis": record["id"], "risk": record["risk"]})
        # E-mails are sent after the transaction is saved.
        self._alerts.send_emails(created)
        # Return the saved analysis as it is stored.
        return self._analyses.get(record["id"])

    # The message shown when an engine has too few cycles.
    def insufficient_message(self, engine_id: str, cycles: int) -> str:
        # The number of cycles required.
        needed = self._s.min_cycles_for_analysis
        # No readings at all: a different sentence.
        if cycles == 0:
            # Say that no readings exist yet.
            return f"{engine_id} has no recorded sensor readings yet; an assessment needs at least {needed} cycles."
        # Some readings exist, but not enough.
        return f"{engine_id} has {cycles} recorded cycles; an assessment needs at least {needed}."

    # ------------------------------------------------------------------ many engines (batch or fleet run)
    # Analyses many engines in chunks and returns a summary of the run.
    def analyze_engines(self, engine_ids: list[str], user: dict | None, *, trigger: str,
                        on_outcome: OutcomeHandler | None = None) -> RunSummary:
        """Analyse engines chunk by chunk.

        Each engine's analysis, its alerts and `on_outcome` (the caller's bookkeeping) commit in one transaction.
        An engine that fails, or has too little history, is reported and the others carry on. Alerts are created
        in-app; the caller sends one summary instead of an e-mail per alert.
        """
        # The running totals for this run.
        summary = RunSummary()
        # The cycle count of every engine, read once for the whole list.
        cycles = self._engines.reading_counts(engine_ids)
        # _chunks splits the list into groups of CHUNK_SIZE engines.
        for chunk in _chunks(engine_ids, CHUNK_SIZE):
            # The time this chunk started; it is recorded in each outcome.
            started = now_iso()
            # Only engines with enough cycles are sent to the AI.
            eligible = [e for e in chunk if cycles.get(e, 0) >= self._s.min_cycles_for_analysis]
            # Run the AI for the eligible engines, or do nothing when there are none.
            results = self._model_results(eligible) if eligible else {}
            # The engine rows of the eligible engines, keyed by id.
            engines = self._engines.get_many(eligible)
            # The newest batch of each eligible engine.
            latest_data = self._batches.latest_data_by_engine(eligible)
            # Process every engine of the chunk, including those that were not eligible.
            for engine_id in chunk:
                # result is: None (too few cycles), a string (why it failed), or a ModelOutput (success).
                result = results.get(engine_id)
                # Each engine gets its own transaction, so one engine's failure cannot undo another's result.
                with self._db.transaction():  # this engine's analysis, alerts and bookkeeping: all or nothing
                    # Too few cycles: record an insufficient-data outcome with the reason text.
                    if result is None:
                        # Record an insufficient-data outcome for this engine.
                        outcome = self._outcome(engine_id, EngineResultStatus.INSUFFICIENT_DATA, started,
                                                message=self.insufficient_message(engine_id, cycles.get(engine_id, 0)))
                    # A string means the AI failed for this engine: record a failed outcome with the reason.
                    elif isinstance(result, str):
                        # Record a failed outcome for this engine, with its reason.
                        outcome = self._outcome(engine_id, EngineResultStatus.FAILED, started, message=result)
                    # Otherwise the AI succeeded: build, save and record the analysis.
                    else:
                        # Build the complete analysis row for this engine.
                        record = self._assemble(result, engines[engine_id], trigger, user, latest_data.get(engine_id))
                        # Save it, keeping the alerts it raised in the outcome.
                        outcome = self._outcome(engine_id, EngineResultStatus.ANALYZED, started, analysis=record,
                                                alerts=tuple(self._save(record)))
                    # The caller (the batch or fleet service) saves its own bookkeeping in the same transaction.
                    if on_outcome:
                        # Hand the outcome to the caller.
                        on_outcome(outcome)
                # Add this outcome to the run totals.
                summary.add(outcome)
        # Return the totals of the whole run.
        return summary

    # ------------------------------------------------------------------ internals
    # Runs the AI on the full histories of some engines and returns their outputs by engine id.
    def _run_model(self, engine_ids: list[str]) -> dict[str, ModelOutput]:
        """Run the AI on these engines' full stored histories; engine id -> its ModelOutput."""
        # The dictionary comprehension turns the list of outputs into engine id -> output.
        outputs = {o.engine_id: o for o in self._runner.run(self._engines.history_frame(engine_ids))}
        # Any requested engine without an output is a failure of the AI run.
        missing = [e for e in engine_ids if e not in outputs]
        # When something is missing, refuse the whole run.
        if missing:
            # Name at most three missing engines in the message.
            raise AnalysisUnavailable(f"The AI engine returned no result for {', '.join(missing[:3])}.")
        # Return the complete set of outputs.
        return outputs

    # Runs the AI for many engines, retrying a failed chunk one engine at a time.
    def _model_results(self, engine_ids: list[str]) -> dict[str, ModelOutput | str]:
        """Model output per engine, or the reason it failed. A failing chunk is re-run engine by engine, so one
        engine's bad data cannot fail the others; if the models themselves are unavailable, every engine fails."""
        # Try the whole chunk in one model call.
        try:
            # The whole chunk succeeded: return its outputs as a plain dictionary.
            return dict(self._run_model(engine_ids))
        # The chunk failed: find out which engines are the problem.
        except AnalysisUnavailable as exc:
            # A single engine failed, or the models themselves are down: every engine in the chunk gets the reason.
            if len(engine_ids) == 1 or not self._runner.is_ready():
                # Map every engine in the chunk to the failure message.
                return {engine_id: exc.message for engine_id in engine_ids}
            # Otherwise log the retry and go one engine at a time below.
            log.warning("Model run failed for a chunk of %s engines; retrying them one by one", len(engine_ids))
        # Retry each engine alone, collecting the results into one dictionary.
        return {e: result for engine_id in engine_ids for e, result in self._model_results([engine_id]).items()}

    # Creates an EngineOutcome; the finish time is taken now.
    @staticmethod
    def _outcome(engine_id: str, status: EngineResultStatus, started: str, **details) -> EngineOutcome:
        # Build the outcome with the start time and the current time as the finish time.
        return EngineOutcome(engine_id, status, started, now_iso(), **details)

    # Converts raw model numbers into the complete analysis row. Nothing is saved here.
    def _assemble(self, output: ModelOutput, engine: dict, trigger: str, user: dict | None,
                  latest_data: dict | None) -> dict:
        """Turn the raw model output into the complete analysis row (business rules + wording); not saved yet."""
        # The predicted remaining life in cycles: the rules below use the model's exact value (as the AI team's notebook
        # does), and the stored, displayed value keeps two decimals.
        rul = output.predicted_rul
        # The remaining life as stored and shown everywhere; the wording uses it too, so "about 83 flight cycles" in the
        # text agrees with the 83 on the page even when the exact prediction is 82.497.
        stored_rul = round(rul, 2)
        # The Health Score, from the RUL and the anomaly flag.
        health = health_score(rul, output.anomaly_flag)
        # The risk level, from the RUL, the Health Score and the anomaly flag.
        risk = classify_risk(rul, health, output.anomaly_flag, self._thresholds)
        # The fixed action for that risk level.
        tier = tier_for(risk)
        # The top sensors, with their trends and explanations.
        factors = build_factors(output)
        # The built-in explanation text, filled in with these facts.
        narrative = self._narrator.narrate(narration_context(
            engine, cycle=output.cycle, rul=stored_rul, health=health, risk=risk.value, anomaly_flag=output.anomaly_flag,
            factors=factors))
        # The full row to save. `**wording_fields(...)` adds the summary, recommendation, factors and source at once.
        return {
            "id": new_id(), "engine_id": output.engine_id, "created_at": now_iso(), "trigger": trigger,
            # The person who asked, or "System" for automatic runs.
            "requested_by": user["id"] if user else None, "requested_by_name": user["name"] if user else "System",
            # The RUL with two decimals (stored_rul above) and the anomaly score with six.
            "cycle": output.cycle, "rul": stored_rul, "health_score": health, "risk": risk.value,
            "anomaly_flag": output.anomaly_flag, "anomaly_score": round(output.anomaly_score, 6),
            "action_label": tier.label, "timeframe": tier.timeframe, **wording_fields(narrative, factors),
            # The model combination name, stored so the assessment says which models produced it.
            "model_version": self._runner.version,
            # The newest data batch included in this assessment (None for data imported before batch tracking).
            "batch_id": latest_data["batch_id"] if latest_data else None,
        }

    # Saves an analysis and evaluates the alert rules against it, inside one transaction.
    def _save(self, record: dict) -> list[dict]:
        """Store the analysis and raise its alerts (inside the caller's transaction). Returns the new alerts."""
        # A nested transaction: it joins any outer one, so everything still saves together.
        with self._db.transaction():
            # Store the assessment row.
            self._analyses.insert(record)
            # Check the alert rules and return the alerts that were created.
            return self._alerts.evaluate(record)

    # Records a failed AI run in the audit trail and raises a High system alert. It never raises errors itself.
    def _report_failure(self, engine_id: str, message: str, user: dict | None) -> None:
        # Try to record the failure.
        try:
            # Write the audit entry with the error text.
            self._audit.record("analysis.failed", user, "engine", engine_id, {"error": message})
            # Raise a High-severity alert for administrators.
            self._alerts.raise_system_alert("High", f"AI analysis of {engine_id} failed: {message}")
        # Reporting must never hide the original error, so any problem here is only logged.
        except Exception:  # reporting must never hide the original error
            # Write the traceback to the log.
            log.exception("Could not record analysis failure")


# A generator: yields successive slices of `size` items from the list.
def _chunks(items: list[str], size: int):
    # range(0, n, size) gives 0, size, 2*size, and so on; each slice takes `size` items from there.
    for i in range(0, len(items), size):
        # `yield` hands one slice to the caller and pauses until the next slice is asked for.
        yield items[i:i + size]
