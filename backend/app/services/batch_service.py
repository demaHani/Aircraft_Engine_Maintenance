# The upload workflow: receive a CSV, validate it, store its readings, analyse the affected engines, and record every step so the screen shows real progress.
# Flow: submit (in the request) -> _process (background) -> _validated -> _plan -> _import -> _analyse -> _finish.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `hashlib` computes the SHA-256 fingerprint of the file.
import hashlib
# `logging` records unexpected errors.
import logging
# `dataclass` writes the constructor for _ImportPlan.
from dataclasses import dataclass
# `PurePath` reads the file name safely, without any folder parts.
from pathlib import PurePath

# numpy and pandas: the numeric and table tools used to compare the upload with the stored data.
import numpy as np
# pandas as a table library, used to compare the upload with stored rows.
import pandas as pd

# The current time as text.
from ..clock import now_iso
# The settings object (the upload size limit, the minimum cycles).
from ..config import Settings
# The database object, used to group writes in transactions.
from ..db.database import Database
# The batch statuses, the per-engine statuses, and the status-rule helpers.
from ..domain.batches import BatchStatus, EngineResultStatus, outcome_status, require_transition
# The engine type text, and the operating-condition numbers per subset.
from ..domain.engines import ENGINE_TYPE, OPERATING_CONDITIONS
# The trigger text for a batch analysis.
from ..domain.enums import TRIGGER_BATCH
# The names of the measurement columns.
from ..domain.sensors import MEASUREMENT_KEYS
# The errors: a conflict (409) and a missing batch or engine (404).
from ..errors import Conflict, NotFound
# The CSV checker, its error type, the problem record and the typed table.
from ..ingestion import InvalidSensorFile, Issue, SensorTable, parse_sensor_csv
# The repositories for the audit trail, batches and engines.
from ..repositories.audit import AuditRepository
# The batch repository: reads and writes batch rows.
from ..repositories.batches import BatchRepository
# The engine repository: reads engines and stored readings.
from ..repositories.engines import EngineRepository
# Writes "1 more problem" or "2 more problems" in the rejection message.
from ..wording import plural
# The alert service, the analysis service, and the outcome records.
from .alert_service import AlertService
# The analysis service: runs the AI on the engines of the batch.
from .analysis_service import AnalysisService
# The outcome record and the run totals.
from .outcomes import EngineOutcome, RunSummary
# The job gate (one bulk job at a time) and the task runner (background threads).
from .processing import ProcessingGate, TaskRunner

# A logger for this module.
log = logging.getLogger(__name__)
# Texts stored on a batch when something stops it. They are shown to the user.
PROCESSING_FAILED = ("Processing stopped because of an unexpected server error before the observations were stored. "
                     "Nothing was imported; upload the file again.")
# Shown when the analysis stops unexpectedly.
ANALYSIS_STOPPED = "The analysis stopped because of an unexpected server error. Retry the failed analyses."
# Shown when a restart interrupted the batch before anything was imported.
INTERRUPTED_BEFORE_IMPORT = "Processing was interrupted by a server restart. Nothing was imported; upload the file again."
# Shown when a restart interrupted the analysis.
INTERRUPTED_ANALYSIS = "The analysis was interrupted by a server restart. Retry the failed analyses."


# The result of comparing an upload with the stored data. It is built before anything is written.
@dataclass(frozen=True)
class _ImportPlan:
    """What importing a validated file would change, worked out before anything is written."""
    readings: pd.DataFrame        # observations not stored yet
    engine_results: list[dict]    # one row per engine in the file
    new_engines: list[tuple]      # engines AeroGuard has never seen
    duplicate_rows: int           # rows identical to an observation already stored
    conflicts: list[Issue]        # rows that differ from an observation already stored


# The batch service. Created once by container.py.
class BatchService:
    # Receives the repositories and services needed by the workflow.
    def __init__(self, db: Database, batches: BatchRepository, engines: EngineRepository, analysis: AnalysisService,
                 alerts: AlertService, audit: AuditRepository, gate: ProcessingGate, tasks: TaskRunner,
                 settings: Settings):
        # Keep the database, the repositories and the analysis service.
        self._db, self._batches, self._engines, self._analysis = db, batches, engines, analysis
        # Keep the alerts, the audit trail, the job gate, the task runner and the settings.
        self._alerts, self._audit, self._gate, self._tasks, self._s = alerts, audit, gate, tasks, settings

    # ------------------------------------------------------------------ queries
    # One page of batches and the total count (for the history table).
    def page(self, page: int, page_size: int) -> tuple[list[dict], int]:
        # (page - 1) * page_size is how many rows the earlier pages used up.
        return self._batches.page((page - 1) * page_size, page_size), self._batches.count()

    # One batch by id, or a 404 error.
    def get(self, batch_id: str) -> dict:
        # Look the batch up.
        batch = self._batches.get(batch_id)
        # Not found: refuse with 404.
        if batch is None:
            # The batch does not exist: refuse with 404.
            raise NotFound("Batch not found.")
        # Return the batch.
        return batch

    # The per-engine outcomes of a batch, after confirming the batch exists.
    def engine_results(self, batch_id: str) -> list[dict]:
        # Raises 404 when the batch is missing.
        self.get(batch_id)
        # Return the outcome rows of this batch.
        return self._batches.engine_results(batch_id)

    # ------------------------------------------------------------------ commands
    # Receives an upload: records it and starts the background processing.
    def submit(self, user: dict, filename: str, content: bytes) -> dict:
        """Record the upload and start processing it in the background. Only one batch is processed at a time."""
        # Build the batch row: a safe file name (no folders, at most 255 characters), the fingerprint, the size, and the uploader.
        row = {"original_filename": PurePath(filename.replace("\\", "/")).name[:255] or "upload.csv",
               "file_hash": hashlib.sha256(content).hexdigest(), "file_size": len(content),
               "uploaded_by": user["id"], "uploaded_by_name": user["name"], "received_at": now_iso()}
        # Check that no other job runs, then create the batch and write its audit record, all in one transaction.
        with self._db.transaction():
            # Refuse if another batch or a fleet run is still going.
            self._gate.ensure_idle()
            # Create the batch row and get its id, such as "B-004".
            batch_id = self._batches.create(row)
            # Audit the upload with its name and size.
            self._audit.record("batch.uploaded", user, "batch", batch_id,
                               {"filename": row["original_filename"], "bytes": row["file_size"]})
        # Start processing in the background. The lambda delays the call until the runner calls it.
        self._tasks.submit(f"batch-{batch_id}", lambda: self._process(batch_id, content, user))
        # Return the batch as it is right now, with status "uploaded".
        return self.get(batch_id)

    # Re-analyses only the engines whose analysis failed in an earlier attempt.
    def retry(self, user: dict, batch_id: str) -> dict:
        """Analyse again the engines whose analysis failed in this batch."""
        # The check and the status change happen in one transaction.
        with self._db.transaction():
            # Raises 404 when the batch is missing.
            self.get(batch_id)
            # The engines to retry: those with a failed analysis.
            failed = self._batches.engine_ids_with_status(batch_id, EngineResultStatus.FAILED)
            # Nothing to retry: refuse.
            if not failed:
                # No failed engines: nothing to retry, so refuse.
                raise Conflict("This batch has no failed engine analyses to retry.")
            # Refuse if another bulk job is running.
            self._gate.ensure_idle()
            # Move the batch back to analyzing, clear its old error and completion time.
            self._transition(batch_id, BatchStatus.ANALYZING, completed_at=None, error_summary=None)
            # Set the failed engines back to pending, and recount the totals.
            self._batches.reset_to_pending(batch_id, failed)
            # Recount the analysed, failed and insufficient engines from the rows.
            self._batches.refresh_analysis_counts(batch_id)
            # Audit the retry with the number of engines.
            self._audit.record("batch.retry", user, "batch", batch_id, {"engines": len(failed)})
        # Start the analysis of those engines in the background; its summary says it reports a retry.
        self._tasks.submit(f"batch-retry-{batch_id}", lambda: self._analyse(batch_id, failed, user, retry=True))
        # Return the batch as it is now.
        return self.get(batch_id)

    # At start-up: finishes off batches that a restart left running.
    def recover_interrupted(self) -> None:
        """On startup: work that was running when the process stopped can never finish, so record it as failed."""
        # Go through every batch that was still in progress.
        for batch in self._batches.active():
            # A batch that was analysing keeps its finished engines; the rest become failed (retryable).
            if batch["status"] == BatchStatus.ANALYZING:
                # Stop the analysis with the restart message.
                self._stop_analysis(batch["id"], INTERRUPTED_ANALYSIS)
            # Earlier stages: nothing was imported, so the batch simply fails (the file must be uploaded again).
            else:
                # Mark the batch failed with the restart message.
                self._transition(batch["id"], BatchStatus.FAILED, error_summary=INTERRUPTED_BEFORE_IMPORT,
                                 completed_at=now_iso())

    # ------------------------------------------------------------------ pipeline (runs in the background)
    # The main background pipeline: validate, plan, import, then analyse.
    def _process(self, batch_id: str, content: bytes, user: dict) -> None:
        """Steps 4-7 of the flow above, run in the background thread."""
        # `try` catches any unexpected error below, so the batch can be marked failed.
        try:
            # Step 4 begins: mark the batch as validating and remember when processing started.
            self._transition(batch_id, BatchStatus.VALIDATING, processing_started_at=now_iso())
            # Validate the file; None means it was rejected and the batch already holds the reasons.
            table = self._validated(batch_id, content)
            # Rejected: nothing more to do.
            if table is None:
                # The batch was stored as rejected; stop here.
                return
            # Step 5: compare the file with the stored data.
            plan = self._plan(table)
            # Conflicting rows reject the whole file; the number of bad rows is reported.
            if plan.conflicts:
                # Add up the rows in the conflicts.
                bad_rows = sum(issue.count for issue in plan.conflicts)
                # Reject the batch with the conflicts listed.
                self._reject(batch_id, plan.conflicts, total_rows=table.total_rows,
                             valid_rows=table.total_rows - bad_rows)
                # Validation rejected the file; stop here.
                return
            # Step 6: mark the batch as importing and record the row counts.
            self._transition(batch_id, BatchStatus.IMPORTING, total_rows=table.total_rows,
                             valid_rows=table.total_rows, total_engines=len(table.engine_ids))
            # Store the new data; this returns the engines that need analysis.
            to_analyse = self._import(batch_id, table, plan)
        # Any unexpected error: log the details and mark the batch failed with a safe message.
        except Exception:
            # Write the traceback to the log.
            log.exception("Batch %s could not be imported", batch_id)
            # Mark the batch failed.
            self._transition(batch_id, BatchStatus.FAILED, error_summary=PROCESSING_FAILED, completed_at=now_iso())
            # The analysis step has nothing to run; stop here.
            return
        # Step 7: analyse the engines that received new data.
        if to_analyse:
            # Run the analysis and then finish the batch.
            self._analyse(batch_id, to_analyse, user)

    # Validates the file and returns its typed table, or None after rejecting the batch.
    def _validated(self, batch_id: str, content: bytes) -> SensorTable | None:
        # The batch record, including the file name and fingerprint.
        batch = self.get(batch_id)
        # An exact repeat of an already imported file is refused, and its original batch is named.
        repeat = self._batches.find_imported_by_hash(batch["file_hash"], batch_id)
        # A matching earlier batch was found: refuse this file.
        if repeat:
            # Reject with a message naming the original batch.
            self._reject(batch_id, [Issue("repeat_upload", f"This exact file was already imported as batch "
                                                           f"{repeat['id']}. Its observations are stored, so nothing "
                                                           f"was imported again.")], duplicate_of=repeat["id"])
            # A repeat was refused: no table is returned.
            return None
        # Try the full validation of the file.
        try:
            # The full validation. Returns the table on success.
            return parse_sensor_csv(batch["original_filename"], content, self._s.max_upload_bytes)
        # The file has problems: reject the batch and store the list of problems.
        except InvalidSensorFile as invalid:
            # Reject the batch with every problem listed.
            self._reject(batch_id, invalid.issues, total_rows=invalid.total_rows, valid_rows=invalid.valid_rows)
            # The file was rejected: no table is returned.
            return None

    # Works out what importing the file would change, without writing anything.
    def _plan(self, table: SensorTable) -> _ImportPlan:
        """Compare the file with what is stored: new observations, identical repeats, and conflicts."""
        # The validated rows of the file.
        incoming = table.frame
        # Which engines of the file already exist.
        known = self._engines.existing_ids(table.engine_ids)
        # The stored readings of those engines.
        stored = self._engines.observations(sorted(known))
        # Nothing stored yet: every row is new.
        if stored.empty:
            # Empty tables for repeats and conflicts; all rows are fresh.
            fresh, repeats, conflicting = incoming, incoming.iloc[0:0], incoming.iloc[0:0]
        # Some data is already stored: compare the rows one by one.
        else:
            # Match each uploaded row with the stored row of the same engine and cycle.
            merged = incoming.merge(stored, on=["engine_id", "cycle"], how="left", suffixes=("", "_stored"),
                                    indicator=True)
            # Rows that matched a stored row (marked "both").
            overlapping = merged[merged["_merge"] == "both"]
            # Among those, the identical ones are repeats; the others conflict.
            identical = _same_measurements(overlapping)
            # Split the matched rows into repeats (identical) and conflicts (different).
            repeats, conflicting = overlapping[identical], overlapping[~identical]
            # Rows with no stored match are new (marked "left_only").
            fresh = merged[merged["_merge"] == "left_only"][incoming.columns]

        # Per engine: the number, first cycle and last cycle of its new rows.
        new_counts = fresh.groupby("engine_id")["cycle"].agg(["count", "min", "max"])
        # Per engine: how many repeated rows it had.
        repeat_counts = repeats.groupby("engine_id").size()
        # The per-engine results, one per engine in the file.
        engine_results = []
        # Build one result for each engine in the file.
        for engine in table.engine_ids:
            # New rows for this engine (zero when there are none).
            count = int(new_counts["count"].get(engine, 0))
            # Record this engine's result row.
            engine_results.append({
                "engine_id": engine, "is_new_engine": engine not in known, "new_readings_count": count,
                "duplicate_readings_count": int(repeat_counts.get(engine, 0)),
                # First and last new cycle; None when there are no new rows.
                "first_cycle": int(new_counts["min"][engine]) if count else None,
                "last_cycle": int(new_counts["max"][engine]) if count else None,
                # Engines with new rows wait for analysis; the others have no new data.
                "status": (EngineResultStatus.PENDING if count else EngineResultStatus.NO_NEW_DATA).value,
            })
        # One row per engine, indexed by engine id, so the subset and unit of new engines can be looked up.
        identities = incoming.drop_duplicates("engine_id").set_index("engine_id")
        # The time the data was received, stamped on the new engines.
        received = now_iso()
        # The engine rows to create: those not known yet.
        new_engines = [(engine, identities.at[engine, "subset"], int(identities.at[engine, "unit"]), ENGINE_TYPE,
                        OPERATING_CONDITIONS[identities.at[engine, "subset"]], received)
                       for engine in table.engine_ids if engine not in known]
        # Return the plan: new rows, per-engine results, new engines, repeat count and conflicts.
        return _ImportPlan(fresh, engine_results, new_engines, len(repeats), _conflict_issues(conflicting))

    # Stores the plan in one transaction. Returns the engines that must be analysed.
    def _import(self, batch_id: str, table: SensorTable, plan: _ImportPlan) -> list[str]:
        """Store the new observations in one transaction. Returns the engines that received new observations."""
        # The engines with new data, which need analysis.
        to_analyse = [r["engine_id"] for r in plan.engine_results if r["status"] == EngineResultStatus.PENDING]
        # The moment the import happened.
        imported_at = now_iso()
        # Everything below is saved together or not at all.
        with self._db.transaction():
            # Register the engines that are new to AeroGuard.
            self._engines.add_engines(plan.new_engines)
            # Store the readings only when there are some; `imported` counts them.
            imported = self._engines.insert_readings(plan.readings, batch_id) if len(plan.readings) else 0
            # Store one result row per engine of the batch.
            self._batches.add_engine_results(batch_id, plan.engine_results)
            # The counters written onto the batch row.
            counts = {
                "total_rows": table.total_rows, "valid_rows": table.total_rows, "imported_rows": imported,
                "duplicate_rows": plan.duplicate_rows, "total_engines": len(plan.engine_results),
                "new_engines": len(plan.new_engines), "updated_engines": len(to_analyse) - len(plan.new_engines),
                "ignored_columns": list(table.ignored_columns), "imported_at": imported_at,
            }
            # Either analysis follows, or the batch is complete at once.
            if to_analyse:
                # Some engines need analysis: move to analyzing.
                self._transition(batch_id, BatchStatus.ANALYZING, **counts)
            else:  # every observation was already stored: nothing to assess
                # Nothing new: the batch is complete right away.
                self._transition(batch_id, BatchStatus.COMPLETED, completed_at=imported_at, **counts)
            # Audit the import with the number of observations stored.
            self._audit.record("batch.imported", None, "batch", batch_id, {"observations": imported})
        # Return the engines that need analysis.
        return to_analyse

    # Runs the analysis for the given engines and then finishes the batch. Stops cleanly on an unexpected error.
    # `retry` is True when a supervisor retried the failed analyses of a finished batch.
    def _analyse(self, batch_id: str, engine_ids: list[str], user: dict, *, retry: bool = False) -> None:
        # `try` catches unexpected errors so the batch can be closed properly.
        try:
            # Each engine's outcome is recorded by _record as soon as it is known; the totals of this run come back.
            summary = self._analysis.analyze_engines(engine_ids, user, trigger=TRIGGER_BATCH,
                                                     on_outcome=lambda outcome: self._record(batch_id, outcome))
        # Unexpected failure: mark the unfinished engines failed, and give the batch a final status.
        except Exception:
            # Write the traceback to the log.
            log.exception("Analysis of batch %s stopped", batch_id)
            # Stop the analysis with a readable message.
            self._stop_analysis(batch_id, ANALYSIS_STOPPED)
            # Stop here: the batch is already closed.
            return
        # The analysis finished normally: set the final status and send the summary of this run.
        self._finish(batch_id, summary, retry=retry)

    # Saves one engine's outcome on its batch row and refreshes the counters. Runs inside the analysis transaction.
    def _record(self, batch_id: str, outcome: EngineOutcome) -> None:
        """Runs inside the transaction that saves the engine's analysis."""
        # Store the engine's status, analysis id, error text and times on its result row.
        self._batches.set_engine_outcome(
            batch_id, outcome.engine_id, status=outcome.status,
            # The analysis id, when there is one.
            analysis_id=outcome.analysis["id"] if outcome.analysis else None, error=outcome.message,
            started_at=outcome.started_at, completed_at=outcome.completed_at)
        # Recount the analysed, failed and insufficient engines so the progress bar is true.
        self._batches.refresh_analysis_counts(batch_id)

    # Sets the batch's final status and sends the one summary notification of the run that just ended.
    def _finish(self, batch_id: str, summary: RunSummary, *, retry: bool) -> None:
        """Set the final status from every engine outcome of the batch, and report what this run did: after a retry,
        only the retried engines, their new alerts and the first failure reason, never the earlier run again."""
        # The batch as it is now, with its counts.
        batch = self.get(batch_id)
        # Completed, partially analysed, or failed, depending on the counts.
        status = outcome_status(batch["analyzed_engines"], batch["failed_engines"])
        # An explanation text for the batch when some analyses failed.
        error = None if status is BatchStatus.COMPLETED else (
            f"{batch['failed_engines']} of {batch['analyzed_engines'] + batch['failed_engines']} engine analyses failed."
            " Their previous assessments are unchanged; retry the failed analyses.")
        # Save the final status, the completion time and the error text.
        self._transition(batch_id, status, completed_at=now_iso(), error_summary=error)
        # The verb used in the notification headline.
        verb = {BatchStatus.COMPLETED: "completed", BatchStatus.PARTIALLY_ANALYZED: "was partially analysed",
                BatchStatus.FAILED: "failed"}[status]
        # A retry says so, because its counts cover only the retried engines.
        after = " after the retry" if retry else ""
        # Send the one summary notification: the batch's new status, then what this run did.
        self._alerts.notify_run_summary(f"Batch {batch_id} {verb}{after}.", summary, batch_id=batch_id)

    # Ends an analysis that stopped unexpectedly: unfinished engines become failed, and the batch gets a final status.
    def _stop_analysis(self, batch_id: str, message: str) -> None:
        """Engines still waiting are marked failed (so they can be retried) and the batch gets a final status."""
        # Make every change in one transaction.
        with self._db.transaction():
            # Mark every engine still pending as failed, with the message.
            self._batches.fail_pending(batch_id, message, now_iso())
            # Recount the outcomes.
            self._batches.refresh_analysis_counts(batch_id)
            # Read the batch with its fresh counts.
            batch = self.get(batch_id)
            # Choose the final status from those counts.
            status = outcome_status(batch["analyzed_engines"], batch["failed_engines"])
            # Save the final status; the message is kept only when the batch did not fully succeed.
            self._transition(batch_id, status, completed_at=now_iso(),
                             error_summary=None if status is BatchStatus.COMPLETED else message)
        # A problem alert for administrators when the batch did not fully succeed.
        if status is not BatchStatus.COMPLETED:
            # Raise a High-severity system alert.
            self._alerts.raise_system_alert("High", f"Batch {batch_id}: {message}")

    # ------------------------------------------------------------------ helpers
    # Ends the batch as rejected, storing the problems so the details page can show them.
    def _reject(self, batch_id: str, issues: list[Issue], *, total_rows: int = 0, valid_rows: int = 0,
                duplicate_of: str | None = None) -> None:
        """End the batch as validation_failed, saving the problems so the details page can list them."""
        # A note such as " (2 more problems listed.)" when there are several problems.
        more = f" ({plural(len(issues) - 1, 'more problem')} listed.)" if len(issues) > 1 else ""
        # Save the rejected status with the problem list and the counts.
        self._transition(batch_id, BatchStatus.VALIDATION_FAILED, issues=[i.to_dict() for i in issues],
                         total_rows=total_rows, valid_rows=valid_rows, duplicate_of=duplicate_of,
                         error_summary=f"The file was not imported. {issues[0].message}{more}", completed_at=now_iso())

    # The only place a batch's status changes: checks the rule, then updates the row only if it is still in the expected status.
    def _transition(self, batch_id: str, target: BatchStatus, **fields) -> None:
        """Move the batch to `target` (if the lifecycle allows it) and save `fields` in the same update."""
        # The batch as it is now.
        batch = self.get(batch_id)
        # Refuse an illegal jump (this raises Conflict).
        require_transition(batch["status"], target)
        # The update succeeds only if the status is still the one we read; otherwise someone else changed it first.
        if not self._batches.update(batch_id, batch["status"], {"status": target.value, **fields}):
            # Tell the caller that the batch changed underneath them.
            raise Conflict(f"Batch {batch_id} changed while it was being updated. Reload and try again.")


# Finds the rows whose measurements equal the stored ones, including the sign of a zero Mach number (setting_2).
def _same_measurements(frame: pd.DataFrame) -> pd.Series:
    """Rows whose every measurement equals the stored one (including the sign of a zero setting_2)."""
    # Start with True for every row, then turn False wherever a value differs.
    same = pd.Series(True, index=frame.index)
    # Compare every measurement column with its stored copy.
    for column in MEASUREMENT_KEYS:
        # `&=` keeps a row True only while every measurement matches.
        same &= frame[column] == frame[f"{column}_stored"]
    # The sign of zero must also match: -0.0 and 0.0 are equal numbers, but the RUL model's flight-condition key treats
    # them as different (repositories/engines.py explains why).
    return same & (np.signbit(frame["setting_2"]) == np.signbit(frame["setting_2_stored"].astype(float)))


# Builds one readable Issue describing the conflicting rows.
def _conflict_issues(conflicting: pd.DataFrame) -> list[Issue]:
    """One readable problem describing rows that contradict stored observations (with an example)."""
    # No conflicts: no issues.
    if conflicting.empty:
        # No conflicts: no issues to report.
        return []
    # All conflicting row numbers, sorted.
    rows = sorted(int(r) for r in conflicting["row"])
    # The first conflicting row, used as the example in the message.
    first = conflicting.sort_values("row").iloc[0]
    # Where the stored value came from: a batch, or data from before batch tracking.
    source = f"batch {first['batch_id']}" if isinstance(first["batch_id"], str) else "data recorded before batch tracking"
    # Text describing the rows: "row 5", or "3 rows, starting at row 5".
    where = f"row {rows[0]}" if len(rows) == 1 else f"{len(rows)} rows, starting at row {rows[0]}"
    # Build the single issue with its example and the advice.
    return [Issue("conflicting_observation",
                  f"{where.capitalize()} {'differs' if len(rows) == 1 else 'differ'} from observations already stored "
                  f"for the same engine and cycle (for example {first['engine_id']} cycle {int(first['cycle'])}, "
                  f"stored from {source}). Stored observations are never overwritten: correct or remove those rows.",
                  None, tuple(rows[:10]), len(rows))]
