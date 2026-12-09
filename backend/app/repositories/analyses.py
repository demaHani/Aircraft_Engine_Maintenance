# SQL for saved assessments (the analyses table) and for fleet-wide analysis runs (the analysis_jobs table).
# An assessment is never edited after it is saved, except its wording. A re-analysis always adds a new row, so the history is complete.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `json` converts the factors list to text and back.
import json

# The database object.
from ..db.database import Database

# The light column list used for lists and tables: every column except the long factor text.
_SUMMARY_COLUMNS = (
    "id, engine_id, created_at, trigger, cycle, rul, health_score, risk, anomaly_flag, anomaly_score,"
    " action_label, timeframe, recommendation, summary, explanation_source, batch_id"
)


# Turns the stored factors text back into a Python list, under the name `factors`.
def _decode(row: dict | None) -> dict | None:
    # Only when a row exists and actually contains the factors text column.
    if row and "factors_json" in row:
        # pop removes the text column while reading it; json.loads turns the text into a list.
        row["factors"] = json.loads(row.pop("factors_json"))
    # Return the row (converted, or unchanged when None).
    return row


# Repository for assessments.
class AnalysisRepository:
    # Runs when the repository is created; keeps the database object.
    def __init__(self, db: Database):
        # Store the database object for the methods below.
        self._db = db

    # Saves a complete assessment row.
    def insert(self, row: dict) -> None:
        # Run the INSERT statement.
        self._db.execute(
            # Twenty columns, twenty ? marks.
            "INSERT INTO analyses (id, engine_id, created_at, trigger, requested_by, requested_by_name, cycle, rul,"
            " health_score, risk, anomaly_flag, anomaly_score, action_label, timeframe, recommendation, summary,"
            " factors_json, explanation_source, model_version, batch_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            # The values in the same order; factors become JSON text; optional values use .get() and may be None.
            (row["id"], row["engine_id"], row["created_at"], row["trigger"], row.get("requested_by"),
             row.get("requested_by_name"), row["cycle"], row["rul"], row["health_score"], row["risk"],
             row["anomaly_flag"], row["anomaly_score"], row["action_label"], row["timeframe"],
             row["recommendation"], row["summary"], json.dumps(row["factors"]), row["explanation_source"],
             row["model_version"], row.get("batch_id")),
        )

    # Reads one assessment by id, with its factors as a Python list.
    def get(self, analysis_id: str) -> dict | None:
        # Read the row, then decode its factors.
        return _decode(self._db.query_one("SELECT * FROM analyses WHERE id = ?", (analysis_id,)))

    # Replaces only the wording of an assessment (after Groq rewrote it); the numbers stay untouched.
    def set_wording(self, analysis_id: str, wording: dict) -> None:
        """Replace an analysis's wording (summary, recommendation, factor explanations); its results stay as stored."""
        # Run the UPDATE on the text columns only.
        self._db.execute(
            # Only the text columns are updated; risk, rul and health_score are not in this statement.
            "UPDATE analyses SET summary = ?, recommendation = ?, factors_json = ?, explanation_source = ? WHERE id = ?",
            (wording["summary"], wording["recommendation"], json.dumps(wording["factors"]),
             wording["explanation_source"], analysis_id))

    # The newest assessment of one engine.
    def latest_for_engine(self, engine_id: str) -> dict | None:
        # Read the newest row for this engine, then decode its factors.
        return _decode(self._db.query_one(
            # ORDER BY created_at DESC LIMIT 1 keeps only the most recent row.
            "SELECT * FROM analyses WHERE engine_id = ? ORDER BY created_at DESC LIMIT 1", (engine_id,)))

    # The history of one engine: light rows, newest first.
    def history_for_engine(self, engine_id: str, limit: int = 200) -> list[dict]:
        # The f-string inserts the fixed column list defined above; the engine id is still passed as a ? value.
        return self._db.query_all(
            f"SELECT {_SUMMARY_COLUMNS}, requested_by_name FROM analyses WHERE engine_id = ?"
            " ORDER BY created_at DESC LIMIT ?", (engine_id, limit))

    # Counts the assessments of one engine.
    def count_for_engine(self, engine_id: str) -> int:
        # Read the count from the single returned row.
        return self._db.query_one("SELECT COUNT(*) AS n FROM analyses WHERE engine_id = ?", (engine_id,))["n"]

    # The newest assessment of every engine, returned as a dictionary keyed by engine id.
    def latest_for_all_engines(self) -> dict[str, dict]:
        # Run the query for every engine's newest row.
        rows = self._db.query_all(
            # The inner SELECT finds each engine's newest created_at; the outer keeps only the row with that time.
            f"SELECT {_SUMMARY_COLUMNS} FROM analyses a WHERE a.created_at ="
            " (SELECT MAX(b.created_at) FROM analyses b WHERE b.engine_id = a.engine_id)")
        # Turn the list of rows into a dictionary: engine id -> its row.
        return {r["engine_id"]: r for r in rows}

    # Counts every assessment in the system (dashboard total).
    def count(self) -> int:
        # Read the total from the single returned row.
        return self._db.query_one("SELECT COUNT(*) AS n FROM analyses")["n"]


# Repository for fleet-wide analysis runs.
class AnalysisJobRepository:
    """Fleet-wide analysis runs."""

    # Runs when the repository is created; keeps the database object.
    def __init__(self, db: Database):
        # Store the database object for the methods below.
        self._db = db

    # Creates a new run in the "running" state with its total engine count.
    def insert(self, job: dict) -> None:
        # Run the INSERT statement.
        self._db.execute(
            # The status 'running' and the counter 0 are written directly; the other values come from the job dictionary.
            "INSERT INTO analysis_jobs (id, status, requested_by, requested_by_name, started_at, total, completed)"
            " VALUES (?, 'running', ?, ?, ?, ?, 0)",
            (job["id"], job.get("requested_by"), job.get("requested_by_name"), job["started_at"], job["total"]))

    # Adds one engine's outcome to the run's counters.
    def record_outcome(self, job_id: str, failed: bool) -> None:
        # Run the UPDATE that adds one to the completed count.
        self._db.execute(
            # `completed + 1` is computed inside the database, so two updates never overwrite each other.
            # `failed + ?` adds 1 when the engine failed, and 0 otherwise.
            "UPDATE analysis_jobs SET completed = completed + 1, failed = failed + ? WHERE id = ?",
            (1 if failed else 0, job_id))

    # Marks a run as completed or failed, and stores the time and any error text.
    def finish(self, job_id: str, status: str, finished_at: str, error: str | None = None) -> None:
        # Run the UPDATE on the run row.
        self._db.execute(
            # AND status = 'running' stops a run that already finished from being changed again.
            "UPDATE analysis_jobs SET status = ?, finished_at = ?, error = ? WHERE id = ? AND status = 'running'",
            (status, finished_at, error, job_id))

    # Reads one run by id.
    def get(self, job_id: str) -> dict | None:
        # Return the matching row, or None.
        return self._db.query_one("SELECT * FROM analysis_jobs WHERE id = ?", (job_id,))

    # The most recently started run, whether it is still running or already finished.
    def latest(self) -> dict | None:
        # Newest start time first; keep one row.
        return self._db.query_one("SELECT * FROM analysis_jobs ORDER BY started_at DESC LIMIT 1")

    # The run currently in progress, if there is one.
    def running(self) -> dict | None:
        # Only rows still marked 'running', newest first, keep one.
        return self._db.query_one("SELECT * FROM analysis_jobs WHERE status = 'running' ORDER BY started_at DESC LIMIT 1")

    # At start-up: any run still marked "running" was cut off by a restart, so mark it failed.
    def fail_running(self, message: str, at: str) -> int:
        """At start-up: a run still marked 'running' was cut off by a restart, so mark it failed."""
        # Returns the number of runs that were marked failed.
        return self._db.execute(
            "UPDATE analysis_jobs SET status = 'failed', finished_at = ?, error = ? WHERE status = 'running'",
            (at, message))
