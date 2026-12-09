# Web addresses for the fleet dashboards, the fleet-wide re-analysis, the maintenance overviews and the report list.

# Blueprint groups the routes; jsonify builds JSON answers.
from flask import Blueprint, jsonify

# The roles, the guard and the helper that reads the current user.
# The roles used for the access rules.
from ..domain.enums import Role
# The guard decorator and the helper that reads the current user.
from ..security.guards import current_user, require_roles
# Converts service results into the JSON shape; `ser` is a short alias.
from . import serializers as ser
# Gives access to the service container.
from . import services
# Reads an optional whole number from the URL.
from .validation import optional_int_arg

# The group of fleet routes; every URL starts with /api.
bp = Blueprint("fleet", __name__, url_prefix="/api")
# Roles that may see the fleet overview. Administrators see it read-only.
OVERSIGHT = (Role.SUPERVISOR, Role.ADMIN)  # administrators see the overview read-only


# GET /api/fleet/summary: dashboard totals.
@bp.get("/fleet/summary")
@require_roles(*OVERSIGHT)
def summary():
    # The service returns the counts and the latest batch as a dictionary.
    data = services().fleet.summary()
    # Build the JSON answer from those values.
    return jsonify({
        "total": data["total"], "counts": data["counts"], "unanalyzed": data["unanalyzed"],
        "outdated": data["outdated"], "assessments": data["assessments"],
        # The batch totals, and the latest batch in JSON form.
        "batches": {"total": data["batches"], "imported": data["imported_batches"],
                    "latest": ser.batch(data["latest_batch"])},
        # The most recent fleet run, or None when none has run.
        "job": ser.job(services().fleet.latest_job()),
    })


# GET /api/fleet/attention: the engines that need attention first.
@bp.get("/fleet/attention")
@require_roles(*OVERSIGHT)
def attention():
    # Default 10; the limit is kept between 1 and 100.
    limit = optional_int_arg("limit", 10)
    # Ask the fleet service for the most urgent engines, limited to that number.
    rows = services().fleet.attention(max(1, min(limit, 100)))
    # Convert each row to the engine JSON shape.
    return jsonify({"engines": [ser.engine(r["engine"], r["analysis"], r["latest_data"]) for r in rows]})


# POST /api/fleet/analysis: start a fleet re-analysis in the background.
@bp.post("/fleet/analysis")
@require_roles(Role.SUPERVISOR)
def start_analysis():
    # 202 means accepted; the run continues in the background.
    return jsonify({"job": ser.job(services().fleet.start_job(current_user()))}), 202


# GET /api/fleet/analysis: progress of the latest fleet run.
@bp.get("/fleet/analysis")
@require_roles(*OVERSIGHT)
def analysis_status():
    # The frontend polls this while a run is going.
    return jsonify({"job": ser.job(services().fleet.latest_job())})


# GET /api/maintenance/recent: the newest maintenance records, each with its engine's current risk.
@bp.get("/maintenance/recent")
@require_roles(Role.SUPERVISOR)
def recent_maintenance():
    # Keep the limit between 1 and 500.
    limit = max(1, min(optional_int_arg("limit", 100), 500))
    # A dictionary from engine id to its latest risk.
    risks = services().fleet.latest_risks()
    # `a | {...}` adds the engineRisk key to each converted record (a dictionary merge, Python 3.9 and later).
    return jsonify({"records": [ser.maintenance(m) | {"engineRisk": risks.get(m["engine_id"])}
                                for m in services().maintenance.recent(limit)]})


# GET /api/maintenance/summary: how well the fleet's maintenance records cover the engines.
@bp.get("/maintenance/summary")
@require_roles(Role.SUPERVISOR)
def maintenance_summary():
    # The service returns the three counts as a dictionary.
    return jsonify(services().maintenance.summary())


# GET /api/reports: the 20 most recently generated PDF reports.
@bp.get("/reports")
@require_roles(Role.ENGINEER, Role.SUPERVISOR, Role.ADMIN)
def recent_reports():
    # Convert each of the newest 20 report records to its JSON shape.
    return jsonify({"reports": [ser.report(r) for r in services().reports.recent(20)]})
