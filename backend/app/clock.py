# The only place that reads the current time and creates unique IDs. Times are stored as UTC text; IDs are random UUIDs.

# Lets type hints such as `-> datetime` use the modern form on any Python 3 version.
from __future__ import annotations

# `threading` provides the lock that lets one thread at a time take the next moment.
import threading
# `uuid` creates random 128-bit identifiers that practically never repeat.
import uuid
# `datetime` is a date plus a time; `timedelta` is a length of time; `timezone` gives the UTC zone.
from datetime import datetime, timedelta, timezone

# The latest moment handed out so far (it starts at the earliest possible moment).
_last = datetime.min.replace(tzinfo=timezone.utc)
# Requests and the background thread ask for the time at once, so one of them at a time may read and advance _last.
_last_lock = threading.Lock()


# Returns the current moment as a datetime object, labelled as UTC.
def utc_now() -> datetime:
    """The current moment, in UTC, always later than every moment returned before it.

    The system clock only moves on at each tick (about 1 to 16 milliseconds on Windows), so two events in the same tick
    would get identical times, and "the latest assessment" or the order of notifications would be ambiguous. A reading
    that would repeat the previous moment (or go back, when the clock is corrected) becomes one microsecond later.
    """
    # `global` lets this function replace the module's _last value.
    global _last
    # One caller at a time, so two threads can never receive the same moment.
    with _last_lock:
        # Read the system clock; `timezone.utc` labels the result as Coordinated Universal Time.
        now = datetime.now(timezone.utc)
        # Keep the reading when it is later than the last moment; otherwise move one microsecond past that moment.
        _last = now if now > _last else _last + timedelta(microseconds=1)
        # Return the new moment.
        return _last


# Converts a datetime to the text format used in the database.
def iso(dt: datetime) -> str:
    """A datetime as ISO-8601 UTC text (the format stored in the database)."""
    # Convert the moment to UTC first, so every stored time uses the same zone.
    # isoformat writes it as text such as 2026-12-02T09:30:00.123456+00:00; timespec="microseconds" always writes six decimals.
    return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")


# The current moment as text, ready to store.
def now_iso() -> str:
    """The current moment as ISO text."""
    # Combine the two steps above: read the clock, then format it.
    return iso(utc_now())


# A moment a number of minutes in the future, as text (used for sign-in lockout end times).
def minutes_from_now_iso(minutes: int) -> str:
    """A moment in the future as ISO text (used for sign-in lockouts)."""
    # Add `minutes` to the current time, then format the result as text.
    return iso(utc_now() + timedelta(minutes=minutes))


# Creates a new unique identifier for a database row or a token.
def new_id() -> str:
    """A new unique identifier for a database row or a token."""
    # uuid4() creates a random identifier; `.hex` writes it as 32 characters (0-9, a-f) without dashes.
    return uuid.uuid4().hex
