# SQL for the maintenance log: the maintenance actions engineers logged against an engine.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# The database object.
from ..db.database import Database


# Repository for maintenance records.
class MaintenanceRepository:
    # Runs when the repository is created; keeps the database object.
    def __init__(self, db: Database):
        # Store the database object for the methods below.
        self._db = db

    # Adds one maintenance record.
    def insert(self, row: dict) -> None:
        # Run the INSERT statement.
        self._db.execute(
            # Eight columns, eight ? marks.
            "INSERT INTO maintenance_records (id, engine_id, performed_on, action, notes, performed_by_id,"
            " performed_by_name, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            # The values, in the same order as the columns.
            (row["id"], row["engine_id"], row["performed_on"], row["action"], row["notes"],
             row["performed_by_id"], row["performed_by_name"], row["created_at"]))

    # Reads one record by its id.
    def get(self, record_id: str) -> dict | None:
        # Return the matching row as a dictionary, or None when no row matches.
        return self._db.query_one("SELECT * FROM maintenance_records WHERE id = ?", (record_id,))

    # Counts the records of one engine (shown on the engine page).
    def count_for_engine(self, engine_id: str) -> int:
        # Read the count from the single returned row, under the name "n".
        return self._db.query_one(
            "SELECT COUNT(*) AS n FROM maintenance_records WHERE engine_id = ?", (engine_id,))["n"]

    # Lists one engine's records, newest first.
    def list_for_engine(self, engine_id: str, limit: int = 500) -> list[dict]:
        """One engine's records, newest work first (ties broken by when they were logged)."""
        # ORDER BY performed_on DESC, created_at DESC: sort by work date (newest first), then by logging time.
        return self._db.query_all(
            "SELECT * FROM maintenance_records WHERE engine_id = ? ORDER BY performed_on DESC, created_at DESC LIMIT ?",
            (engine_id, limit))

    # Lists the newest records across all engines.
    def list_recent(self, limit: int = 100) -> list[dict]:
        """Latest records across the fleet (supervisor's Maintenance Activity view)."""
        # The same ordering as above, but across every engine, limited to `limit` rows.
        return self._db.query_all(
            "SELECT * FROM maintenance_records ORDER BY performed_on DESC, created_at DESC LIMIT ?", (limit,))

    # Fleet totals: the number of records, and the number of engines that have at least one record.
    def summary(self) -> dict:
        """Fleet totals: number of records and number of engines that have at least one."""
        # COUNT(DISTINCT engine_id) counts each engine once, however many records it has.
        row = self._db.query_one(
            "SELECT COUNT(*) AS events, COUNT(DISTINCT engine_id) AS engines FROM maintenance_records")
        # Rename the columns to the names the service uses.
        return {"events": row["events"], "engines_with_records": row["engines"]}
