# SQL for alerting: the alert rules, the alerts they raise, and who received each alert (the deliveries).
# Three tables: a rule raises many alerts; each alert is delivered to many users, once per channel (in_app or email).

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `json` converts the stored roles list to text and back.
import json

# The database object.
from ..db.database import Database


# Converts a stored rule row into normal Python values.
def _rule(row: dict | None) -> dict | None:
    """Turn stored text and integers back into Python values (JSON list of roles, True/False)."""
    # Only convert when a row was found; a None row passes through unchanged.
    if row:
        # The roles were saved as JSON text; json.loads turns the text back into a Python list.
        row["recipient_roles"] = json.loads(row["recipient_roles"])
        # The database stores True and False as 1 and 0; bool() converts the number back.
        row["enabled"] = bool(row["enabled"])
    # Return the converted row (or None).
    return row


# Repository for alert rules: the conditions that raise alerts.
class AlertRuleRepository:
    # Runs when the repository is created; keeps the database object.
    def __init__(self, db: Database):
        # Store the database object for the methods below.
        self._db = db

    # Counts the rules; zero means a brand-new installation.
    def count(self) -> int:
        # Read the number of rows from the single returned row.
        return self._db.query_one("SELECT COUNT(*) AS n FROM alert_rules")["n"]

    # Adds one rule.
    def insert(self, row: dict) -> None:
        # Run the INSERT statement.
        self._db.execute(
            # Eleven columns, eleven ? marks.
            "INSERT INTO alert_rules (id, name, rule_type, threshold, min_risk, severity, recipient_roles, enabled,"
            " created_at, updated_at, updated_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            # row.get(...) returns None for missing optional values; enabled defaults to True and is stored as 1.
            (row["id"], row["name"], row["rule_type"], row.get("threshold"), row.get("min_risk"), row["severity"],
             json.dumps(row["recipient_roles"]), 1 if row.get("enabled", True) else 0, row["created_at"],
             row["created_at"], row.get("updated_by")))

    # Reads one rule by id, converted to Python values.
    def get(self, rule_id: str) -> dict | None:
        # Read the row, then convert it with _rule().
        return _rule(self._db.query_one("SELECT * FROM alert_rules WHERE id = ?", (rule_id,)))

    # Lists every rule, oldest first, converted to Python values.
    def list_all(self) -> list[dict]:
        # A list comprehension: converts each row with _rule().
        return [_rule(r) for r in self._db.query_all("SELECT * FROM alert_rules ORDER BY created_at, name")]

    # Lists only the switched-on rules (the ones checked after each analysis).
    def list_enabled(self) -> list[dict]:
        # WHERE enabled = 1 keeps only the active rules.
        return [_rule(r) for r in self._db.query_all("SELECT * FROM alert_rules WHERE enabled = 1 ORDER BY created_at")]

    # Changes some fields of a rule and records who changed it.
    def update(self, rule_id: str, fields: dict, updated_at: str, updated_by: str) -> None:
        # Copy the given fields so the caller's dictionary is not modified.
        values = dict(fields)
        # Convert the roles list to JSON text, which is how it is stored.
        if "recipient_roles" in values:
            # Convert the roles list to JSON text, as it is stored.
            values["recipient_roles"] = json.dumps(values["recipient_roles"])
        # Convert True and False to 1 and 0.
        if "enabled" in values:
            # Convert True and False to 1 and 0.
            values["enabled"] = 1 if values["enabled"] else 0
        # The only columns that may be changed.
        allowed = {"name", "threshold", "min_risk", "severity", "recipient_roles", "enabled"}
        # Keep only the allowed names.
        keys = [k for k in values if k in allowed]
        # Nothing allowed to change: stop here.
        if not keys:
            # Nothing allowed to change: stop here.
            return
        # Build "name = ?, threshold = ?" and so on; the names come from the allow-list.
        assignments = ", ".join(f"{k} = ?" for k in keys)
        # Run the UPDATE statement.
        self._db.execute(
            # Also set updated_at and updated_by, then choose the rule by its id.
            f"UPDATE alert_rules SET {assignments}, updated_at = ?, updated_by = ? WHERE id = ?",
            [values[k] for k in keys] + [updated_at, updated_by, rule_id])


# Repository for raised alerts.
class AlertRepository:
    # Runs when the repository is created; keeps the database object.
    def __init__(self, db: Database):
        # Store the database object for the methods below.
        self._db = db

    # Stores a new open alert; returns True only when it was really stored.
    def insert(self, row: dict) -> bool:
        """Insert an open alert. Returns False when the same rule already has an open alert for the engine
        (a unique index enforces it, so concurrent analyses cannot both create one)."""
        # execute returns the number of rows inserted: 1 when stored, 0 when the conflict rule ignored it.
        return self._db.execute(
            # Ten columns; the status is written as the text 'open' directly.
            "INSERT INTO alerts (id, rule_id, engine_id, analysis_id, batch_id, kind, severity, message, status,"
            " created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open', ?) ON CONFLICT DO NOTHING",
            (row["id"], row.get("rule_id"), row.get("engine_id"), row.get("analysis_id"), row.get("batch_id"),
             row["kind"], row["severity"], row["message"], row["created_at"])) == 1

    # Reads one alert by id.
    def get(self, alert_id: str) -> dict | None:
        # Return the matching row, or None.
        return self._db.query_one("SELECT * FROM alerts WHERE id = ?", (alert_id,))

    # Marks an open alert as acknowledged; returns False when it was already acknowledged.
    def acknowledge(self, alert_id: str, user_id: str, user_name: str, at: str) -> bool:
        # AND status = 'open' means only an open alert can be acknowledged, so a second press changes nothing.
        changed = self._db.execute(
            "UPDATE alerts SET status = 'acknowledged', acknowledged_by = ?, acknowledged_by_name = ?,"
            " acknowledged_at = ? WHERE id = ? AND status = 'open'", (user_id, user_name, at, alert_id))
        # changed > 0 means one row was updated.
        return changed > 0

    # Lists the newest alerts, each with counts of its deliveries per channel (the administrator's alert log).
    def recent_with_delivery_totals(self, limit: int) -> list[dict]:
        """Newest alerts with per-channel delivery outcome counts (for the administrator's alert log)."""
        # Read the alerts that match the query; each row carries the alert and its delivery totals.
        return self._db.query_all(
            # a.* is every column of the alert; each SUM counts the deliveries that match its condition.
            "SELECT a.*,"
            " SUM(CASE WHEN d.channel = 'in_app' THEN 1 ELSE 0 END) AS in_app,"
            " SUM(CASE WHEN d.channel = 'email' AND d.status = 'delivered' THEN 1 ELSE 0 END) AS email_delivered,"
            " SUM(CASE WHEN d.channel = 'email' AND d.status = 'failed' THEN 1 ELSE 0 END) AS email_failed,"
            " SUM(CASE WHEN d.channel = 'email' AND d.status = 'skipped' THEN 1 ELSE 0 END) AS email_skipped"
            # LEFT JOIN keeps alerts that have no deliveries yet; their counts become empty (NULL).
            " FROM alerts a LEFT JOIN alert_deliveries d ON d.alert_id = a.id"
            # GROUP BY a.id gives one result row per alert; newest first; at most `limit` rows.
            " GROUP BY a.id ORDER BY a.created_at DESC LIMIT ?", (limit,))


# Repository for deliveries: who received which alert, and whether it worked.
class DeliveryRepository:
    # Runs when the repository is created; keeps the database object.
    def __init__(self, db: Database):
        # Store the database object for the methods below.
        self._db = db

    # Records one delivery; a second identical delivery is ignored.
    def insert(self, row: dict) -> None:
        # Run the INSERT statement.
        self._db.execute(
            # Seven columns, seven ? marks; DO NOTHING protects against recording the same delivery twice.
            "INSERT INTO alert_deliveries (id, alert_id, recipient_id, channel, status, detail, delivered_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (alert_id, recipient_id, channel) DO NOTHING",
            (row["id"], row["alert_id"], row["recipient_id"], row["channel"], row["status"], row.get("detail"),
             row["delivered_at"]))

    # Lists every delivery of one alert with the recipient's name and role (the administrator's view).
    def for_alert(self, alert_id: str) -> list[dict]:
        # Run the query and return its rows.
        return self._db.query_all(
            # JOIN users adds the recipient's name and role to each delivery row.
            "SELECT d.*, u.name AS recipient_name, u.role AS recipient_role FROM alert_deliveries d"
            " JOIN users u ON u.id = d.recipient_id WHERE d.alert_id = ? ORDER BY u.username, d.channel",
            (alert_id,))

    # The notification inbox of one user: their newest in-app deliveries with the alert details.
    def inbox(self, user_id: str, limit: int) -> list[dict]:
        """A user's `limit` newest in-app notifications, joined with the alert text, newest first."""
        # Read the inbox rows for this user, newest first.
        return self._db.query_all(
            # Columns come from both tables; `AS` gives each one a clear name in the result.
            "SELECT d.id AS delivery_id, d.status AS delivery_status, d.delivered_at, d.read_at,"
            " a.id AS alert_id, a.engine_id, a.batch_id, a.severity, a.message, a.status AS alert_status,"
            " a.created_at, a.acknowledged_by_name, a.acknowledged_at, a.kind"
            # JOIN links each delivery to its alert; WHERE keeps only this user's in-app rows.
            " FROM alert_deliveries d JOIN alerts a ON a.id = d.alert_id"
            # Newest first; the delivery id settles equal times, so a longer list always starts with the shorter one.
            " WHERE d.recipient_id = ? AND d.channel = 'in_app' ORDER BY a.created_at DESC, d.id DESC LIMIT ?",
            (user_id, limit))

    # How many in-app notifications a user has, and how many of them are unread.
    def inbox_counts(self, user_id: str) -> dict:
        """{"total": all of the user's in-app notifications, "unread": those not read yet}."""
        # COUNT(*) counts every row; SUM adds 1 for each unread row (read_at IS NULL is 1 or 0), and COALESCE turns
        # the empty sum of a user without notifications into 0.
        return self._db.query_one(
            "SELECT COUNT(*) AS total, COALESCE(SUM(read_at IS NULL), 0) AS unread FROM alert_deliveries"
            " WHERE recipient_id = ? AND channel = 'in_app'", (user_id,))

    # Reads one delivery row by its id.
    def get(self, delivery_id: str) -> dict | None:
        # Return the matching row, or None.
        return self._db.query_one("SELECT * FROM alert_deliveries WHERE id = ?", (delivery_id,))

    # True when this alert was delivered to this user (used to check permission before acknowledging).
    def has_delivery(self, alert_id: str, recipient_id: str) -> bool:
        # LIMIT 1 stops at the first match, which is all that is needed.
        return self._db.query_one(
            "SELECT 1 AS found FROM alert_deliveries WHERE alert_id = ? AND recipient_id = ? LIMIT 1",
            (alert_id, recipient_id)) is not None

    # Marks one notification as read, but only for its own recipient and only when it was unread.
    def mark_read(self, delivery_id: str, user_id: str, at: str) -> bool:
        # `read_at IS NULL` means only unread rows are changed, so the first read time is kept.
        return self._db.execute(
            "UPDATE alert_deliveries SET read_at = ? WHERE id = ? AND recipient_id = ? AND read_at IS NULL",
            (at, delivery_id, user_id)) > 0

    # Marks every unread in-app notification of one user as read.
    def mark_all_read(self, user_id: str, at: str) -> None:
        # Run the UPDATE for every unread in-app row of this user.
        self._db.execute(
            "UPDATE alert_deliveries SET read_at = ? WHERE recipient_id = ? AND channel = 'in_app' AND read_at IS NULL",
            (at, user_id))
