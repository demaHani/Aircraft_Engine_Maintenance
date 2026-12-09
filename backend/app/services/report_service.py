# Builds the downloadable PDF report from the saved results, and logs that it was made. It never runs the AI models.
# Two downloads of the same assessment are therefore identical, and a report is fast to produce.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# Time and identifier helpers: a new unique id, and the current time as text.
from ..clock import new_id, now_iso
# The database object, used to group the log writes in one transaction.
from ..db.database import Database
# Says whether the latest assessment is current or outdated.
from ..domain.batches import assessment_state
# The error for an engine that has no assessment to report.
from ..errors import Conflict
# The function that draws the PDF from a dictionary of data.
from ..reports.pdf_builder import build_engine_report
# The repositories for assessments, the audit trail, maintenance records and the report log.
from ..repositories.analyses import AnalysisRepository
# The audit trail repository.
from ..repositories.audit import AuditRepository
# The maintenance repository: reads the engine's records.
from ..repositories.maintenance import MaintenanceRepository
# The report log repository: stores one row per PDF.
from ..repositories.reports import ReportRepository
# The engine service, used to read the engine.
from .engine_service import EngineService


# The report service. Created once by container.py.
class ReportService:
    """Renders saved results as a PDF. It never runs the AI models."""

    # Receives the repositories and services used to gather the data.
    def __init__(self, db: Database, engines: EngineService, analyses: AnalysisRepository,
                 maintenance: MaintenanceRepository, reports: ReportRepository, audit: AuditRepository):
        # Keep the database and the analysis repository.
        self._db, self._engines, self._analyses = db, engines, analyses
        # Keep the maintenance repository, the report log and the audit trail.
        self._maintenance, self._reports, self._audit = maintenance, reports, audit

    # Builds the PDF for one engine. Returns the bytes and the suggested file name.
    def engine_report(self, engine_id: str, user: dict) -> tuple[bytes, str]:
        """(PDF bytes, file name) for the engine's latest assessment."""
        # The engine, or a 404 when it does not exist.
        engine = self._engines.require(engine_id)
        # The newest assessment; a report needs one.
        analysis = self._analyses.latest_for_engine(engine_id)
        # No assessment yet: there is nothing to report.
        if analysis is None:
            # Refuse with a clear explanation.
            raise Conflict("This engine has no assessment yet, so there is nothing to report.")
        # The newest data for the engine, to say whether the assessment is current.
        latest_data = self._engines.latest_data(engine_id)
        # The moment of generation, used in the file name and on the report.
        generated_at = now_iso()
        # Give the PDF builder everything it needs, as one dictionary.
        pdf = build_engine_report({
            "engine": engine, "analysis": analysis, "latest_data": latest_data,
            # Whether the assessment includes the newest data.
            "assessment": assessment_state(analysis, latest_data),
            # The last 20 assessments, for the trend chart and the history table.
            "history": self._analyses.history_for_engine(engine_id, limit=20),
            # The last 10 maintenance records.
            "maintenance": self._maintenance.list_for_engine(engine_id, limit=10),
            # Who generated the report, and when.
            "generated_by": user["name"], "generated_at": generated_at,
        })
        # The file name, for example "AeroGuard_FD001_7_2026-12-02.pdf".
        filename = f"AeroGuard_{engine_id}_{generated_at[:10]}.pdf"  # [:10] is the YYYY-MM-DD part of the timestamp
        # Log the report and audit it, in one transaction.
        with self._db.transaction():
            # Store one row in the report log: who made it, which assessment, and the file details.
            self._reports.insert({"id": new_id(), "engine_id": engine_id, "analysis_id": analysis["id"],
                                  "generated_by": user["id"], "generated_by_name": user["name"],
                                  "generated_at": generated_at, "filename": filename, "size_bytes": len(pdf)})
            # Write the audit entry for the report.
            self._audit.record("report.generated", user, "engine", engine_id, {"analysis": analysis["id"]})
        # Return the PDF bytes and the file name.
        return pdf, filename

    # The newest report log entries.
    def recent(self, limit: int = 10) -> list[dict]:
        # Read up to `limit` of the newest log rows.
        return self._reports.recent(limit)
