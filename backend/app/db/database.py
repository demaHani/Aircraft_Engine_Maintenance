# The only code that opens the SQLite file and runs SQL. Every other module gets data through this object's six operations.
# Uses plain `sqlite3` from Python's standard library, one connection per thread.

# Lets the hints in this file use modern syntax (for example `dict | None`) on any Python 3 version.
from __future__ import annotations

# `sqlite3` is Python's built-in SQLite library. It ships with Python, so nothing extra needs installing.
import sqlite3
# `threading` gives thread-local storage (see `threading.local()` below) and the thread tools.
import threading
# `contextmanager` turns a generator function into something that can be used with `with`.
from contextlib import contextmanager
# `Path` works with file and folder paths.
from pathlib import Path
# Type hints: Any = any type, Iterable/Iterator/Sequence = kinds of collections, Protocol = an interface definition.
from typing import Any, Iterable, Iterator, Protocol, Sequence


# A Protocol lists the methods a class must have, like an interface. Nothing is implemented here; SqliteDatabase does that.
class Database(Protocol):
    """What every database adapter must offer (see the module comment above)."""
    # `...` means "no body": only the method signature is declared here.
    # Runs one SQL change (INSERT, UPDATE, DELETE) and returns the number of rows changed.
    def execute(self, sql: str, params: Sequence[Any] = ()) -> int: ...
    # Runs the same SQL change for many rows at once (fast bulk writes).
    def executemany(self, sql: str, rows: Iterable[Sequence[Any]]) -> None: ...
    # Reads every matching row; each row is returned as a dictionary.
    def query_all(self, sql: str, params: Sequence[Any] = ()) -> list[dict]: ...
    # Reads one row as a dictionary, or None when nothing matches.
    def query_one(self, sql: str, params: Sequence[Any] = ()) -> dict | None: ...
    # Starts a group of changes that are all saved together, or all undone.
    def transaction(self) -> Any: ...
    # Closes the connection.
    def close(self) -> None: ...


# The real implementation, working on a SQLite file.
class SqliteDatabase:
    """SQLite with one connection per thread (the fleet job runs in its own thread)."""

    # Runs when the object is created, for example SqliteDatabase("backend/instance/aeroguard.db").
    def __init__(self, path: str):
        # Remember the file path so later connections can open the same file.
        self._path = path
        # A thread-local box: every thread keeps its own connection inside it.
        self._local = threading.local()
        # ":memory:" is a temporary database that lives only in RAM, so there is no folder to create.
        if path != ":memory:":  # ":memory:" = a temporary in-memory database (no file)
            # `.parent` is the folder that holds the file. mkdir creates it when it is missing.
            # parents=True also creates missing parent folders; exist_ok=True means "no error if it already exists".
            Path(path).parent.mkdir(parents=True, exist_ok=True)  # create backend/instance/ if missing

    # Returns this thread's connection, creating and configuring it the first time.
    # The leading underscore marks the method as internal; only methods of this class call it.
    def _conn(self) -> sqlite3.Connection:
        """This thread's connection, opened and configured on first use."""
        # Read this thread's stored connection; getattr returns None when nothing has been stored yet.
        conn = getattr(self._local, "conn", None)
        # First use in this thread: open and configure a new connection.
        if conn is None:
            # isolation_level=None: no hidden automatic transactions; transaction() starts them explicitly.
            # timeout=30: wait up to 30 seconds for a lock held by another thread before giving up.
            conn = sqlite3.connect(self._path, isolation_level=None, timeout=30)  # open the file (created if missing)
            # Rows can be read by column name and converted to dictionaries.
            conn.row_factory = sqlite3.Row  # rows can be read by column name and turned into dictionaries
            # PRAGMA changes a SQLite setting. foreign_keys=ON makes SQLite refuse links to rows that do not exist.
            conn.execute("PRAGMA foreign_keys = ON")  # switch on checks that links between tables are valid
            # busy_timeout=30000: wait up to 30000 milliseconds (30 seconds) when the database is busy.
            conn.execute("PRAGMA busy_timeout = 30000")
            # The journal settings apply to a real file only, not to the RAM-only database.
            if self._path != ":memory:":
                # WAL (write-ahead log): readers and one writer can work at the same time.
                conn.execute("PRAGMA journal_mode = WAL")
                # NORMAL: fewer disk flushes. A power cut may lose the very last change, but the file stays consistent.
                conn.execute("PRAGMA synchronous = NORMAL")
            # Store the connection in this thread's box for next time.
            self._local.conn = conn
            # `depth` counts how many transaction() blocks are open in this thread; it starts at 0.
            self._local.depth = 0  # how many `with transaction()` blocks are currently open in this thread
        # Return the connection, either just created or stored earlier.
        return conn

    # Runs a change (INSERT, UPDATE, DELETE) and returns how many rows it touched.
    def execute(self, sql, params=()):
        # `?` values from `params` are sent separately from the SQL text; tuple() turns them into a fixed sequence.
        # .rowcount is the number of rows that were changed.
        return self._conn().execute(sql, tuple(params)).rowcount

    # Runs one statement for many parameter sets, for example inserting thousands of readings.
    def executemany(self, sql, rows):
        # Each row becomes a tuple; the whole list is sent to SQLite in one call.
        self._conn().executemany(sql, [tuple(r) for r in rows])

    # Reads every matching row and returns them as a list of plain dictionaries.
    def query_all(self, sql, params=()):
        # fetchall() collects every row; dict(r) turns each sqlite3.Row into a dictionary.
        return [dict(r) for r in self._conn().execute(sql, tuple(params)).fetchall()]

    # Reads at most one row. Returns a dictionary, or None when no row matches.
    def query_one(self, sql, params=()):
        # fetchone() returns the first row, or None when there is none.
        row = self._conn().execute(sql, tuple(params)).fetchone()
        # `dict(row) if row else None`: convert when a row exists, otherwise return None.
        return dict(row) if row else None

    # @contextmanager makes this method usable with `with db.transaction():`.
    @contextmanager
    def transaction(self) -> Iterator[None]:
        """`with db.transaction(): ...` = everything inside is saved together, or not at all.

        Nested use is allowed: an inner `with` simply joins the outer transaction, so a service can call another
        service that also uses a transaction, and everything is still committed once, at the outermost level.
        """
        # Get this thread's connection.
        conn = self._conn()
        # If a transaction is already open in this thread, do not start a second one; only count the new block.
        if self._local.depth > 0:  # join the enclosing transaction
            # Count one more open block.
            self._local.depth += 1
            # Start a block that always runs its cleanup, even on error.
            try:
                # Pause here: the code of the `with` block runs now.
                yield
            # `finally` runs whatever happened inside the block.
            finally:
                # Whatever happened, the nesting counter goes back down by one.
                self._local.depth -= 1
            # Stop here: the outer transaction will commit or roll back everything.
            return
        # Outermost block: BEGIN IMMEDIATE starts a transaction and takes the write lock straight away.
        conn.execute("BEGIN IMMEDIATE")
        # Mark that a transaction is now open in this thread.
        self._local.depth = 1
        # `try` watches the block for errors.
        try:
            yield                          # the code inside the `with` block runs here
        # BaseException catches every kind of error, including ones that are not ordinary Exceptions.
        except BaseException:
            # Any error: undo every change made inside the block.
            conn.execute("ROLLBACK")       # any error: undo every change made inside the block
            # Re-raise the same error so the caller still sees it.
            raise
        # `else` runs only when the block finished without any error.
        else:
            # No error: save all changes permanently.
            conn.execute("COMMIT")         # no error: save all changes permanently
        # `finally` always runs; it clears the open-transaction mark.
        finally:
            # No transaction is open any more in this thread.
            self._local.depth = 0

    # Closes this thread's connection (used by tests and at shutdown).
    def close(self) -> None:
        # Read the stored connection, if there is one.
        conn = getattr(self._local, "conn", None)
        # Only close a connection that actually exists.
        if conn is not None:
            # Close the connection to the file.
            conn.close()
            # Forget it, so the next use opens a new one.
            self._local.conn = None
