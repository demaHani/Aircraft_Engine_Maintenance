# Runs the SQL migration files in name order, each once, so the database tables always match the code.
# Forward-only: a migration is never undone automatically; new changes are added as new numbered files.

# Lets type hints such as `list[str]` be written in the modern form on any Python 3 version.
from __future__ import annotations

# `logging` writes a line when a migration is applied.
import logging
# `Path` finds the migrations folder and reads its files.
from pathlib import Path

# `now_iso` gives the current UTC time as text, stored in the "applied_at" column.
from ..clock import now_iso
# `Database` is the interface type; the function receives the SqliteDatabase object at run time.
from .database import Database

# A logger for this module ("app.db.migrations"), so log lines show where they came from.
log = logging.getLogger(__name__)
# The folder that holds the .sql files: the "migrations" folder next to this file.
MIGRATIONS_DIR = Path(__file__).parent / "migrations"


# Splits the text of one .sql file into a list of single statements.
def _statements(script: str) -> list[str]:
    """Split a .sql file into single statements: drop whole-line `--` comments, then split at every `;`."""
    # Keep only the lines that do NOT start with `--` (SQL comment lines). splitlines() cuts the text into lines.
    lines = [ln for ln in script.splitlines() if not ln.strip().startswith("--")]
    # Join the kept lines back into one text and split it at every `;`, which ends a statement.
    # `.strip()` removes spaces and newlines around each statement, and empty pieces are dropped.
    return [s.strip() for s in "\n".join(lines).split(";") if s.strip()]


# The main function: applies every migration file that is not yet recorded. Returns the names applied during this call.
def migrate(db: Database) -> list[str]:
    """Apply every migration file not yet recorded. Returns the versions applied."""
    # Create the bookkeeping table if it does not exist yet. `IF NOT EXISTS` makes it safe to repeat at every start.
    db.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        "version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    # Read the names of the migrations already applied, into a set (a collection with no duplicates).
    done = {r["version"] for r in db.query_all("SELECT version FROM schema_migrations")}
    # The list of migrations applied during THIS run.
    applied: list[str] = []
    # glob("*.sql") finds every .sql file; sorted() puts them in name order, so 0001 runs before 0002.
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        # `path.stem` is the file name without ".sql", for example "0001_initial". Skip the ones already applied.
        if path.stem in done:
            # Already applied earlier: skip to the next file.
            continue
        # One transaction per file: the file is applied completely and recorded, or not at all.
        with db.transaction():
            # Run every statement of the file, one by one.
            for stmt in _statements(path.read_text(encoding="utf-8")):
                # Run this single statement (CREATE TABLE, ALTER, INSERT...) inside the open transaction.
                db.execute(stmt)
            # Record that this file is now applied. The `?` placeholders receive the name and the current time.
            db.execute(
                "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                (path.stem, now_iso()),
            )
        # Write a log line, for example "Applied migration 0001_initial".
        log.info("Applied migration %s", path.stem)
        # Remember the name for the return value.
        applied.append(path.stem)
    # Return the names applied in this run; the list is empty when the database was already up to date.
    return applied
