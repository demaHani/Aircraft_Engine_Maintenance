# Web addresses for notifications, alert acknowledgement, and the administrator's alert pages.
# Users see only their own inbox. The alert admin routes are for administrators only.

# Blueprint groups the routes; jsonify builds JSON answers.
from flask import Blueprint, jsonify

# The roles used for the access rules.
from ..domain.enums import Role
# The guard decorator and the helper that reads the current user.
from ..security.guards import current_user, require_roles
# Converts service results into the JSON shape; `ser` is a short alias.
from . import serializers as ser
# Gives access to the service container.
from . import services
# Input helpers: the JSON body and an optional whole number from the URL.
from .validation import json_body, optional_int_arg

# The group of notification routes; every URL starts with /api.
bp = Blueprint("notifications", __name__, url_prefix="/api")
# How many of the newest notifications the inbox lists when the browser does not say. The browser asks for 100 more
# each time the person wants to see older ones (hooks/useNotifications.ts).
INBOX_PAGE = 100


# GET /api/notifications?limit=N: the signed-in user's newest N notifications, and the counts of all of them.
@bp.get("/notifications")
@require_roles()
def inbox():
    # How many to list: the number asked for (at least 1), or one page.
    limit = max(1, optional_int_arg("limit", INBOX_PAGE))
    # The signed-in user.
    user = current_user()
    # Convert the newest notifications of this user to their JSON shape.
    items = [ser.notification(n) for n in services().alerts.inbox(user, limit)]
    # The unread and total counts cover every notification, including those beyond the list.
    counts = services().alerts.inbox_counts(user)
    # The list and the two counts.
    return jsonify({"notifications": items, "unread": counts["unread"], "total": counts["total"]})


# POST /api/notifications/read-all: mark every notification as read.
@bp.post("/notifications/read-all")
@require_roles()
def read_all():
    # The service marks all of this user's notifications as read.
    services().alerts.mark_all_read(current_user())
    # Confirm the change.
    return jsonify({"ok": True})


# POST /api/notifications/<id>/read: mark one notification as read.
@bp.post("/notifications/<delivery_id>/read")
@require_roles()
def read_one(delivery_id: str):
    # The delivery id belongs to the recipient; the service checks it is this user's notification.
    services().alerts.mark_read(current_user(), delivery_id)
    # Confirm the change.
    return jsonify({"ok": True})


# POST /api/alerts/<id>/acknowledge: confirm an alert has been dealt with.
@bp.post("/alerts/<alert_id>/acknowledge")
@require_roles()
def acknowledge(alert_id: str):
    # The service records who acknowledged the alert and when, and returns the alert.
    alert = services().alerts.acknowledge(current_user(), alert_id)
    # Send the key facts of the acknowledgement back to the browser.
    return jsonify({"alertId": alert["id"], "status": alert["status"], "acknowledgedBy": alert["acknowledged_by_name"],
                    "acknowledgedAt": alert["acknowledged_at"]})


# GET /api/alerts: the administrator's alert log.
@bp.get("/alerts")
@require_roles(Role.ADMIN)
def alert_log():
    # Keep the limit between 1 and 200.
    limit = max(1, min(optional_int_arg("limit", 50), 200))
    # Convert each recent alert to its JSON shape.
    return jsonify({"alerts": [ser.alert_log(a) for a in services().alerts.recent_alerts(limit)]})


# GET /api/alerts/<id>/deliveries: who received one alert, and whether delivery worked.
@bp.get("/alerts/<alert_id>/deliveries")
@require_roles(Role.ADMIN)
def deliveries(alert_id: str):
    # One entry per recipient and channel.
    return jsonify({"deliveries": [ser.delivery(d) for d in services().alerts.delivery_status(alert_id)]})


# GET /api/alert-rules: every alert rule.
@bp.get("/alert-rules")
@require_roles(Role.ADMIN)
def rules():
    # Convert each rule to its JSON shape.
    return jsonify({"rules": [ser.alert_rule(r) for r in services().alerts.list_rules()]})


# PATCH /api/alert-rules/<id>: change the editable fields of a rule.
@bp.patch("/alert-rules/<rule_id>")
@require_roles(Role.ADMIN)
def update_rule(rule_id: str):
    # Read the JSON body with the requested changes.
    data = json_body()
    # Maps the camelCase names sent by the browser to the service's snake_case names. Anything not in this map is ignored.
    mapping = {"enabled": "enabled", "threshold": "threshold", "minRisk": "min_risk", "severity": "severity",
               "recipientRoles": "recipient_roles"}
    # A dictionary comprehension that keeps only the mapped fields, under their new names.
    changes = {mapping[k]: v for k, v in data.items() if k in mapping}
    # Apply the changes and return the updated rule.
    return jsonify({"rule": ser.alert_rule(services().alerts.update_rule(current_user(), rule_id, changes))})
