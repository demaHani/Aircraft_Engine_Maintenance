# Web addresses for the engine pages: lists, details, sensor charts, analyses, maintenance and the PDF report.
# Who may call what is defined by the role tuples below. Administrators may look at engines but not change them.

# Blueprint groups the routes; Response sends a raw file (the PDF); jsonify builds JSON answers.
from flask import Blueprint, Response, jsonify

# The roles and the guard decorator.
from ..domain.enums import Role
# The guard decorator and the helper that reads the current user.
from ..security.guards import current_user, require_roles
# Converts service results into the JSON shape; `ser` is a short alias.
from . import serializers as ser
# Gives access to the service container.
from . import services
# Input helpers: the JSON body and an optional whole number from the URL.
from .validation import json_body, optional_int_arg

# The group of engine routes; every URL starts with /api/engines.
bp = Blueprint("engines", __name__, url_prefix="/api/engines")
# Roles that may change an engine (run an analysis, log maintenance).
OPERATORS = (Role.ENGINEER, Role.SUPERVISOR)
# Roles that may look at an engine. Administrators can review engines, but only read them.
VIEWERS = (Role.ENGINEER, Role.SUPERVISOR, Role.ADMIN)  # administrators can review engines, read-only


# GET /api/engines: the list of all engines with their latest assessment.
@bp.get("")
# *VIEWERS spreads the tuple into separate arguments for the guard.
@require_roles(*VIEWERS)  # *VIEWERS spreads the tuple into separate arguments
def list_engines():
    # Each entry is converted by serializers.engine() from the rows the fleet service returns.
    return jsonify({"engines": [ser.engine(r["engine"], r["analysis"], r["latest_data"])
                                for r in services().fleet.fleet()]})


# GET /api/engines/<id>: one engine and its counts.
@bp.get("/<engine_id>")  # <engine_id> is a URL part that Flask passes to the function, for example /api/engines/FD001_7
@require_roles(*VIEWERS)
def get_engine(engine_id: str):
    # The service returns one dictionary with everything the page header needs.
    detail = services().engines.detail(engine_id)
    # Build the JSON answer: the engine plus its three counts.
    return jsonify({
        "engine": ser.engine(detail["engine"], detail["analysis"], detail["latest_data"]),
        "recordedCycles": detail["recorded_cycles"], "analysisCount": detail["analysis_count"],
        "maintenanceCount": detail["maintenance_count"],
    })


# GET /api/engines/<id>/telemetry/<sensor>: one sensor's readings for the chart.
@bp.get("/<engine_id>/telemetry/<sensor>")
@require_roles(*VIEWERS)
def telemetry(engine_id: str, sensor: str):
    # optional_int_arg reads ?limit=; None means the full history.
    points = services().engines.telemetry(engine_id, sensor, optional_int_arg("limit"))
    # Send the engine, the sensor and the converted points.
    return jsonify({"engineId": engine_id, "sensor": sensor, "points": [ser.telemetry_point(p) for p in points]})


# GET /api/engines/<id>/analyses: the assessment history of one engine.
@bp.get("/<engine_id>/analyses")
@require_roles(*VIEWERS)
def analyses(engine_id: str):
    # Convert every saved assessment of the engine to its JSON shape.
    return jsonify({"analyses": [ser.analysis(a) for a in services().engines.history(engine_id)]})


# POST /api/engines/<id>/analyses: run a fresh analysis now.
@bp.post("/<engine_id>/analyses")
@require_roles(*OPERATORS)
def run_analysis(engine_id: str):
    # Run the AI and the rule layer, save the result, and return it. 201 means a new assessment was created.
    return jsonify({"analysis": ser.analysis(services().analysis.analyze_engine(engine_id, current_user()))}), 201


# POST /api/engines/<id>/analyses/<analysis id>/explanation: ask the language model for better wording.
@bp.post("/<engine_id>/analyses/<analysis_id>/explanation")
@require_roles(*VIEWERS)
def explain_analysis(engine_id: str, analysis_id: str):
    """Language-model wording for a stored analysis, written once and then stored. Results never change."""
    # The service writes the wording once, stores it, and returns the analysis.
    analysis = services().explanations.explain(engine_id, analysis_id, current_user())
    # Send the updated analysis back.
    return jsonify({"analysis": ser.analysis(analysis)})


# GET /api/engines/<id>/maintenance: the maintenance log of one engine.
@bp.get("/<engine_id>/maintenance")
@require_roles(*VIEWERS)
def maintenance(engine_id: str):
    # Convert every maintenance record of the engine to its JSON shape.
    return jsonify({"records": [ser.maintenance(m) for m in services().maintenance.for_engine(engine_id)]})


# POST /api/engines/<id>/maintenance: log a maintenance action (engineers only).
@bp.post("/<engine_id>/maintenance")
@require_roles(Role.ENGINEER)
def log_maintenance(engine_id: str):
    # Read the JSON body with the action, the notes and the date.
    data = json_body()
    # data.get reads each field; notes default to empty text; the date defaults to today inside the service.
    record = services().maintenance.log_action(current_user(), engine_id, action=data.get("action"),
                                               notes=data.get("notes", ""), performed_on=data.get("date"))
    # 201 means the record was created.
    return jsonify({"record": ser.maintenance(record)}), 201


# GET /api/engines/<id>/report.pdf: download the PDF report.
@bp.get("/<engine_id>/report.pdf")
@require_roles(*VIEWERS)
def report_pdf(engine_id: str):
    # The report service builds the PDF bytes and the file name.
    pdf, filename = services().reports.engine_report(engine_id, current_user())
    # Content-Disposition "attachment" makes the browser download the file under this name instead of showing it.
    # Cache-Control no-store: the report must never be served from a cache.
    return Response(pdf, mimetype="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"',
                             "Cache-Control": "no-store", "Access-Control-Expose-Headers": "Content-Disposition"})
