# SQL for the audit trail: writes one permanent row per important action, and reads the newest ones for administrators.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `json` converts Python dictionaries to text and back.
import json

# `new_id` makes a unique id for each event; `now_iso` gives the current time as text.
from ..clock import new_id, now_iso
# The database object.
from ..db.database import Database


# Repository for the audit trail.
class AuditRepository:
    # Runs when the repository is created; keeps the database object.
    def __init__(self, db: Database):
        # Store the database object for the methods below.
        self._db = db

    # Adds one audit row. Services call this after important actions.
    def record(self, action: str, actor: dict | None, target_type: str | None = None,
               target_id: str | None = None, detail: dict | None = None) -> None:
        """Append one audit event (never updated or deleted afterwards)."""
        # Run the INSERT statement.
        self._db.execute(
            # Eight columns, eight ? marks.
            "INSERT INTO audit_events (id, occurred_at, actor_id, actor_name, action, target_type, target_id, detail_json)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            # `actor["id"] if actor else None`: take the id when there is an actor, otherwise store NULL.
            # `json.dumps(detail or {}, default=str)`: the extra facts as JSON text; an empty object when none are given.
            (new_id(), now_iso(), actor["id"] if actor else None, actor["name"] if actor else None,
             action, target_type, target_id, json.dumps(detail or {}, default=str)),
        )

    # Reads the newest events, for the administrator's view.
    def recent(self, limit: int = 50) -> list[dict]:
        """Newest events first, with detail_json turned back into a dictionary called `detail`."""
        # ORDER BY occurred_at DESC puts the newest first; LIMIT keeps at most `limit` rows.
        rows = self._db.query_all("SELECT * FROM audit_events ORDER BY occurred_at DESC LIMIT ?", (limit,))
        # Each row's JSON text becomes a Python dictionary. pop() removes the text column while reading it.
        for r in rows:
            # Replace the JSON text with the decoded dictionary, stored under the name "detail".
            r["detail"] = json.loads(r.pop("detail_json"))
        # Return the rows, newest first.
        return rows
