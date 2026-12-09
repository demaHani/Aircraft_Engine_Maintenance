# SQL for the log of generated PDF reports: one row for every report made (who, when, which engine and assessment).

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# The database object.
from ..db.database import Database


# Repository for the report log.
class ReportRepository:
    """Log of generated PDF reports."""

    # Runs when the repository is created; keeps the database object.
    def __init__(self, db: Database):
        # Store the database object for the methods below.
        self._db = db

    # Records one generated report.
    def insert(self, row: dict) -> None:
        # Run the INSERT statement.
        self._db.execute(
            # Eight columns, eight ? marks.
            "INSERT INTO reports (id, engine_id, analysis_id, generated_by, generated_by_name, generated_at,"
            " filename, size_bytes) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            # The values from the dictionary, in the same order as the columns above.
            (row["id"], row["engine_id"], row["analysis_id"], row["generated_by"], row["generated_by_name"],
             row["generated_at"], row["filename"], row["size_bytes"]))

    # Lists the newest reports, for the Reports page.
    def recent(self, limit: int = 20) -> list[dict]:
        # Newest first, at most `limit` rows.
        return self._db.query_all("SELECT * FROM reports ORDER BY generated_at DESC LIMIT ?", (limit,))
