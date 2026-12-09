# Maintenance log: engineers record what was done on an engine. Validates and stores records, and provides their lists and totals.
# Checks: the engine must exist, the action must be on the fixed list, notes are at most 1000 characters, and the date is real and not in the future.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `date` gives today's date and parses YYYY-MM-DD text.
from datetime import date

# Time and identifier helpers: a new unique id, and the current time as text.
from ..clock import new_id, now_iso
# The database object, used to group the writes in one transaction.
from ..db.database import Database
# The fixed list of allowed maintenance actions.
from ..domain.defaults import MAINTENANCE_ACTIONS
# The errors: 404 for a missing engine, 422 for invalid input.
from ..errors import NotFound, ValidationError
# The repositories for the audit trail, the engines and the maintenance records.
from ..repositories.audit import AuditRepository
# The engine repository: checks that engines exist.
from ..repositories.engines import EngineRepository
# The maintenance repository: stores and reads records.
from ..repositories.maintenance import MaintenanceRepository

# The longest allowed note, in characters.
MAX_NOTES = 1000


# The maintenance log service. Created once by container.py.
class MaintenanceService:
    # Receives the database, the repositories and the audit log.
    def __init__(self, db: Database, engines: EngineRepository, records: MaintenanceRepository, audit: AuditRepository):
        # Keep each dependency for the methods below.
        self._db, self._engines, self._records, self._audit = db, engines, records, audit

    # Validates and saves one maintenance record.
    def log_action(self, user: dict, engine_id: str, *, action: str, notes: str = "",
                   performed_on: str | None = None) -> dict:
        """Validate and store one maintenance record (and audit it)."""
        # The engine must exist.
        if self._engines.get(engine_id) is None:
            # Refuse with 404.
            raise NotFound("Engine not found.")
        # The action must be one of the fixed choices.
        if action not in MAINTENANCE_ACTIONS:
            # Refuse any other action text.
            raise ValidationError("Choose one of the listed maintenance actions.")
        # Notes are optional text: anything else (a number or a list sent to the API) is refused.
        if not isinstance(notes or "", str):
            # Report the expected type.
            raise ValidationError("Notes must be text.")
        # Remove surrounding spaces; `(notes or "")` treats a missing note as empty.
        notes = (notes or "").strip()
        # Refuse notes that are too long.
        if len(notes) > MAX_NOTES:
            # Report the limit.
            raise ValidationError(f"Notes must be at most {MAX_NOTES} characters.")
        # Check the date, or use today when no date was given.
        performed_on = self._valid_date(performed_on)
        # The record to store. The engineer's name is kept so the history still shows it later.
        record = {"id": new_id(), "engine_id": engine_id, "performed_on": performed_on, "action": action,
                  "notes": notes, "performed_by_id": user["id"], "performed_by_name": user["name"],
                  "created_at": now_iso()}
        # Save the record and its audit entry together, so both happen or neither does.
        with self._db.transaction():
            # Insert the record.
            self._records.insert(record)
            # Write the audit entry that names the action and the record.
            self._audit.record("maintenance.logged", user, "engine", engine_id, {"action": action, "record": record["id"]})
        # Return the stored record as read back from the database.
        return self._records.get(record["id"])

    # All records of one engine, after confirming that the engine exists.
    def for_engine(self, engine_id: str) -> list[dict]:
        # The engine must exist.
        if self._engines.get(engine_id) is None:
            # Refuse with 404.
            raise NotFound("Engine not found.")
        # Return the engine's records, newest first.
        return self._records.list_for_engine(engine_id)

    # The newest records across the whole fleet.
    def recent(self, limit: int = 100) -> list[dict]:
        # Return up to `limit` of the newest records.
        return self._records.list_recent(limit)

    # Totals for the supervisor's maintenance summary, named the way the frontend reads them.
    def summary(self) -> dict:
        """Fleet maintenance coverage (already in the camelCase shape the frontend reads)."""
        # The counts of records and of engines that have at least one record.
        stats = self._records.summary()
        # The total number of engines in the fleet.
        total_engines = self._engines.count()
        # Build the answer in the names the frontend expects.
        return {"enginesWithRecords": stats["engines_with_records"],
                # Engines without any record = all engines minus those with records.
                "enginesWithoutRecords": total_engines - stats["engines_with_records"],
                "totalEvents": stats["events"]}

    # Checks a date text. An empty value means today; the date must be real and not in the future.
    @staticmethod
    def _valid_date(value: str | None) -> str:
        """Today when empty; otherwise a real, non-future YYYY-MM-DD date."""
        # No date given: use today.
        if not value:
            # Return today's date as text.
            return date.today().isoformat()
        # Try to read the text as a date.
        try:
            # Parse the text as a date; this fails on invalid text.
            parsed = date.fromisoformat(value)
        # Not a real date (for example "2026-13-40", or a number): refuse with a clear message.
        except (TypeError, ValueError) as exc:
            # Keep the original error as the cause.
            raise ValidationError("Date must be in YYYY-MM-DD format.") from exc
        # A future date is refused.
        if parsed > date.today():
            # Explain the rule.
            raise ValidationError("A maintenance action cannot be dated in the future.")
        # Return the date in YYYY-MM-DD text form.
        return parsed.isoformat()
