# SQL for the two sign-in safety tables: the failed-attempt counters (login_throttle) and the signed-out tokens (revoked_tokens).
# Counters are kept per (username, device), so one attacker cannot lock out a real user from another device.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# The database object.
from ..db.database import Database


# Repository for the failed sign-in counters, one row per (username, device).
class LoginThrottleRepository:
    """Failed sign-in counters per (username, client)."""

    # Runs when the repository is created; keeps the database object.
    def __init__(self, db: Database):
        # Store the database object for the methods below.
        self._db = db

    # Reads the counter row for one username and device; returns None when there are no failures yet.
    def get(self, username_key: str, client: str) -> dict | None:
        # The two ? marks take username_key and client.
        return self._db.query_one("SELECT * FROM login_throttle WHERE username_key = ? AND client = ?",
                                  (username_key, client))

    # Writes the counter: inserts a new row, or updates the existing one for this username and device.
    def save(self, username_key: str, client: str, failures: int, locked_until: str | None, at: str) -> None:
        # Insert a new counter, or update the existing one for this pair ("upsert").
        # `excluded.x` means "the value we just tried to insert".
        self._db.execute(
            # ON CONFLICT (username_key, client) DO UPDATE: if the pair already exists, update it instead of failing.
            "INSERT INTO login_throttle (username_key, client, failures, locked_until, updated_at)"
            " VALUES (?, ?, ?, ?, ?) ON CONFLICT (username_key, client)"
            " DO UPDATE SET failures = excluded.failures, locked_until = excluded.locked_until,"
            " updated_at = excluded.updated_at", (username_key, client, failures, locked_until, at))

    # Deletes the counter after a successful sign-in, so the failures start again from zero.
    def clear(self, username_key: str, client: str) -> None:
        """Forget the failures after a successful sign-in."""
        # Remove the row for this username and device.
        self._db.execute("DELETE FROM login_throttle WHERE username_key = ? AND client = ?", (username_key, client))


# Repository for signed-out tokens. Their ids are kept until the tokens would have expired anyway.
class RevokedTokenRepository:
    """Access tokens ended by signing out, kept until their natural expiry."""

    # Runs when the repository is created; keeps the database object.
    def __init__(self, db: Database):
        # Store the database object for the methods below.
        self._db = db

    # Records a signed-out token, and removes old rows that no longer matter.
    def revoke(self, jti: str, expires_at: str, now: str) -> None:
        # Housekeeping: delete rows whose tokens have already expired, because they can no longer be used anyway.
        self._db.execute("DELETE FROM revoked_tokens WHERE expires_at < ?", (now,))  # housekeeping
        # Store this token's id. DO NOTHING means: if it is already stored, leave it as it is.
        self._db.execute("INSERT INTO revoked_tokens (jti, expires_at) VALUES (?, ?) ON CONFLICT (jti) DO NOTHING",
                         (jti, expires_at))

    # True when this token id has been signed out, so the request must be refused.
    def is_revoked(self, jti: str) -> bool:
        # SELECT 1 returns a row when the token is found; `is not None` turns that into True or False.
        return self._db.query_one("SELECT 1 AS found FROM revoked_tokens WHERE jti = ?", (jti,)) is not None
