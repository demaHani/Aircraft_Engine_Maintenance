# SQL for sensor-data batches (the data_batches table) and for the outcome of each engine inside a batch (batch_engine_results).
# Batches move through statuses by "compare-and-set": a change applies only if the batch is still in the expected status.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `json` converts the validation-issue and column lists to text and back.
import json

# The database object.
from ..db.database import Database
# ACTIVE_STATUSES: the statuses that mean "still running". EngineResultStatus: the per-engine outcome values.
from ..domain.batches import ACTIVE_STATUSES, EngineResultStatus

# Python field name -> the database column that stores it as JSON text.
_JSON_FIELDS = {"issues": "issues_json", "ignored_columns": "ignored_columns_json"}
# The only columns update() may change. Anything else raises an error, so a typo cannot damage the wrong column.
_UPDATABLE = {
    "status", "processing_started_at", "imported_at", "completed_at", "total_rows", "valid_rows", "imported_rows",
    "duplicate_rows", "total_engines", "new_engines", "updated_engines", "error_summary", "duplicate_of",
    # `*` unpacks the JSON column names into this set.
    *_JSON_FIELDS.values(),
}
# The active statuses as plain text values, for the SQL IN (...) list.
_ACTIVE = tuple(s.value for s in ACTIVE_STATUSES)


# Converts the JSON text columns of a batch row back to Python lists.
def _decode(row: dict | None) -> dict | None:
    # Only for a real row.
    if row:
        # For each JSON field: read the text column, remove it, and store the parsed value under the field's name.
        for field, column in _JSON_FIELDS.items():
            # Decode this JSON column back into a Python list.
            row[field] = json.loads(row.pop(column))
    # Return the row (converted, or unchanged when None).
    return row


# Builds "?,?,?" for a list of values, one ? per value.
def _marks(values) -> str:
    # One "?" for each value, joined with commas.
    return ",".join("?" for _ in values)


# Repository for batches and their per-engine results.
class BatchRepository:
    """Sensor-data batches and the per-engine outcome of each one."""

    # Runs when the repository is created; keeps the database object.
    def __init__(self, db: Database):
        # Store the database object for the methods below.
        self._db = db

    # ---- batches
    # Creates a new batch and returns its id, such as "B-004".
    def create(self, row: dict) -> str:
        """Insert a new batch in status 'uploaded'. Run inside a write transaction (the number is MAX + 1)."""
        # The next number is the largest existing one plus 1; COALESCE gives 0 when there are no batches yet.
        seq = self._db.query_one("SELECT COALESCE(MAX(seq), 0) + 1 AS n FROM data_batches")["n"]
        # Format the number with three digits: 4 becomes "B-004".
        batch_id = f"B-{seq:03d}"
        # Run the INSERT statement.
        self._db.execute(
            # The status 'uploaded' is written directly; the other values come from the dictionary.
            "INSERT INTO data_batches (id, seq, original_filename, file_hash, file_size, uploaded_by, uploaded_by_name,"
            " status, received_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'uploaded', ?)",
            (batch_id, seq, row["original_filename"], row["file_hash"], row["file_size"], row["uploaded_by"],
             row["uploaded_by_name"], row["received_at"]))
        # Give the caller the new id.
        return batch_id

    # Reads one batch by id.
    def get(self, batch_id: str) -> dict | None:
        # Read the row, then decode its JSON columns.
        return _decode(self._db.query_one("SELECT * FROM data_batches WHERE id = ?", (batch_id,)))

    # One page of batches, newest first. OFFSET skips the earlier pages.
    def page(self, offset: int, limit: int) -> list[dict]:
        # Read `limit` rows after skipping `offset` rows, newest (highest sequence number) first.
        rows = self._db.query_all("SELECT * FROM data_batches ORDER BY seq DESC LIMIT ? OFFSET ?", (limit, offset))
        # Decode the JSON columns of each row.
        return [_decode(r) for r in rows]

    # Counts all batches (used for paging).
    def count(self) -> int:
        # Read the total from the single returned row.
        return self._db.query_one("SELECT COUNT(*) AS n FROM data_batches")["n"]

    # Counts the batches whose data was successfully imported.
    def imported_count(self) -> int:
        # `IS NOT NULL` means the imported_at time has been set.
        return self._db.query_one("SELECT COUNT(*) AS n FROM data_batches WHERE imported_at IS NOT NULL")["n"]

    # The newest batch.
    def latest(self) -> dict | None:
        # Highest sequence number first; keep one row, then decode it.
        return _decode(self._db.query_one("SELECT * FROM data_batches ORDER BY seq DESC LIMIT 1"))

    # All batches that are still running, oldest first.
    def active(self) -> list[dict]:
        # The IN (...) list gets one ? per active status; the status values are passed separately.
        rows = self._db.query_all(f"SELECT * FROM data_batches WHERE status IN ({_marks(_ACTIVE)}) ORDER BY seq",
                                  _ACTIVE)
        # Decode the JSON columns of each row.
        return [_decode(r) for r in rows]

    # An earlier batch with the same file fingerprint whose data was imported, used to refuse exact repeats.
    def find_imported_by_hash(self, file_hash: str, exclude_id: str) -> dict | None:
        """An earlier batch with byte-identical content whose observations were imported."""
        # Read the oldest matching batch, skipping the batch itself, then decode it.
        return _decode(self._db.query_one(
            # `id <> ?` skips the batch itself; the oldest matching batch is returned.
            "SELECT * FROM data_batches WHERE file_hash = ? AND id <> ? AND imported_at IS NOT NULL"
            " ORDER BY seq LIMIT 1", (file_hash, exclude_id)))

    # Changes a batch, but only if its current status is the one the caller expects.
    def update(self, batch_id: str, expected_status: str, fields: dict) -> bool:
        """Apply `fields` only if the batch is still in `expected_status`. Returns False when it was not."""
        # Convert the JSON fields to JSON text and rename them to their column names.
        values = {_JSON_FIELDS.get(k, k): (json.dumps(v) if k in _JSON_FIELDS else v) for k, v in fields.items()}
        # Any column name that is not on the allow-list is an error.
        unknown = set(values) - _UPDATABLE
        # Refuse the change when an unknown column was requested.
        if unknown:
            # Refuse the change: at least one column name is not allowed.
            raise ValueError(f"Not updatable: {sorted(unknown)}")
        # Build "status = ?, imported_at = ?" and so on.
        assignments = ", ".join(f"{k} = ?" for k in values)
        # Update only when the status still matches; `changed == 1` means the row was updated.
        changed = self._db.execute(f"UPDATE data_batches SET {assignments} WHERE id = ? AND status = ?",
                                   [*values.values(), batch_id, expected_status])
        # True when exactly one row changed, False when the status had already moved on.
        return changed == 1

    # Recounts the analysed, failed and insufficient engines from the per-engine rows.
    def refresh_analysis_counts(self, batch_id: str) -> None:
        """Recount analysed / failed / insufficient engines from the per-engine results (never drifts)."""
        # A sub-query that counts the engines of this batch with one given status.
        count = "(SELECT COUNT(*) FROM batch_engine_results WHERE batch_id = ? AND status = ?)"
        # Run the three counts in one UPDATE statement.
        self._db.execute(
            # Three counts updated in one statement; each uses the same sub-query shape with its own status value.
            f"UPDATE data_batches SET analyzed_engines = {count}, failed_engines = {count},"
            f" insufficient_engines = {count} WHERE id = ?",
            # The values for the sub-queries: each one needs its batch id and status; the last ? is the batch id again.
            (batch_id, EngineResultStatus.ANALYZED.value, batch_id, EngineResultStatus.FAILED.value,
             batch_id, EngineResultStatus.INSUFFICIENT_DATA.value, batch_id))

    # ---- per-engine results
    # Adds one result row per engine of the batch, all in one go.
    def add_engine_results(self, batch_id: str, rows: list[dict]) -> None:
        # Insert every engine's row in one call.
        self._db.executemany(
            "INSERT INTO batch_engine_results (batch_id, engine_id, is_new_engine, new_readings_count,"
            " duplicate_readings_count, first_cycle, last_cycle, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            # A list comprehension builds one tuple per engine; int(...) turns True and False into 1 and 0.
            [(batch_id, r["engine_id"], int(r["is_new_engine"]), r["new_readings_count"],
              r["duplicate_readings_count"], r["first_cycle"], r["last_cycle"], r["status"]) for r in rows])

    # All engine outcomes of one batch, with the risk and Health Score of their assessment (if there is one).
    def engine_results(self, batch_id: str) -> list[dict]:
        """Per-engine outcome with the resulting assessment (when one was saved)."""
        # Run the query and return its rows.
        return self._db.query_all(
            # LEFT JOIN keeps engines that have no assessment; their risk and the other fields come out empty.
            "SELECT r.*, a.risk AS risk, a.health_score AS health_score, a.rul AS rul FROM batch_engine_results r"
            " LEFT JOIN analyses a ON a.id = r.analysis_id WHERE r.batch_id = ? ORDER BY r.engine_id", (batch_id,))

    # The engine ids of a batch that have one given status (used for retries).
    def engine_ids_with_status(self, batch_id: str, status: EngineResultStatus) -> list[str]:
        # Read the engines of this batch that have the given status.
        rows = self._db.query_all(
            "SELECT engine_id FROM batch_engine_results WHERE batch_id = ? AND status = ? ORDER BY engine_id",
            (batch_id, status.value))
        # Keep only the id text from each row.
        return [r["engine_id"] for r in rows]

    # Stores the result of analysing one engine in a batch.
    def set_engine_outcome(self, batch_id: str, engine_id: str, *, status: EngineResultStatus,
                           analysis_id: str | None, error: str | None, started_at: str, completed_at: str) -> None:
        # Run the UPDATE on this one engine's row of this batch.
        self._db.execute(
            "UPDATE batch_engine_results SET status = ?, analysis_id = ?, error_message = ?, started_at = ?,"
            " completed_at = ? WHERE batch_id = ? AND engine_id = ?",
            (status.value, analysis_id, error, started_at, completed_at, batch_id, engine_id))

    # Puts the chosen engines back to "pending" before a retry, clearing their old error and times.
    def reset_to_pending(self, batch_id: str, engine_ids: list[str]) -> None:
        # Run the UPDATE on every chosen engine of this batch.
        self._db.execute(
            # NULL clears the error and the two times.
            "UPDATE batch_engine_results SET status = ?, error_message = NULL, started_at = NULL, completed_at = NULL"
            f" WHERE batch_id = ? AND engine_id IN ({_marks(engine_ids)})",
            [EngineResultStatus.PENDING.value, batch_id, *engine_ids])

    # After a restart: every engine still "pending" is marked failed so that it can be retried.
    def fail_pending(self, batch_id: str, message: str, at: str) -> None:
        # Run the UPDATE on the pending rows of this batch.
        self._db.execute(
            "UPDATE batch_engine_results SET status = ?, error_message = ?, completed_at = ?"
            " WHERE batch_id = ? AND status = ?",
            (EngineResultStatus.FAILED.value, message, at, batch_id, EngineResultStatus.PENDING.value))

    # ---- cross-cutting queries
    # For each engine: the most recent batch that added new observations for it.
    def latest_data_by_engine(self, engine_ids: list[str] | None = None) -> dict[str, dict]:
        """engine id -> {batch_id, received_at} of the most recently received batch that added observations."""
        # The outer query keeps the row whose batch has the highest sequence number for that engine.
        sql = (
            "SELECT r.engine_id, b.id AS batch_id, b.received_at FROM batch_engine_results r"
            " JOIN data_batches b ON b.id = r.batch_id WHERE r.new_readings_count > 0 AND b.seq = ("
            # The inner query finds the highest batch sequence number for the same engine.
            "  SELECT MAX(b2.seq) FROM batch_engine_results r2 JOIN data_batches b2 ON b2.id = r2.batch_id"
            "  WHERE r2.engine_id = r.engine_id AND r2.new_readings_count > 0)")
        # params starts empty; it gets values only when the query is limited to some engines.
        params: list = []
        # When the caller asks about specific engines, add a filter.
        if engine_ids is not None:
            # An empty list means there is nothing to look up.
            if not engine_ids:
                # No engines requested: nothing to look up.
                return {}
            # Keep only the requested engines, with one ? per engine.
            sql += f" AND r.engine_id IN ({_marks(engine_ids)})"
            # The engine ids become the values for those ? marks.
            params = list(engine_ids)
        # Build the dictionary: engine id -> {batch_id, received_at}.
        return {r["engine_id"]: {"batch_id": r["batch_id"], "received_at": r["received_at"]}
                for r in self._db.query_all(sql, params)}
