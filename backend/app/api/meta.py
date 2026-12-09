# Reference lists the frontend needs, and the administrator's platform-status address.
# The backend is the single source of truth: change a value here and the frontend shows it without being edited.

# Blueprint groups the routes; jsonify builds JSON answers.
from flask import Blueprint, jsonify

# Every constant the frontend needs, imported from the place where it is defined.
from ..ai.explanation import NO_SIGNIFICANT_FACTOR
# The list of maintenance actions an engineer may choose from.
from ..domain.defaults import MAINTENANCE_ACTIONS
# The fleet groups (subsets) that the upload accepts.
from ..domain.engines import SUPPORTED_SUBSETS
# The risk-level texts and the role texts.
from ..domain.enums import RISK_VALUES, ROLE_VALUES, Role
# The disclaimer text shown on pages and in reports.
from ..domain.recommendations import DISCLAIMER
# The data dictionary (the operating settings and the sensors) and the list of columns an uploaded file must have.
from ..domain.sensors import FILE_COLUMNS, OPERATING_SETTINGS, SENSORS, Measurement
# The guard decorator.
from ..security.guards import require_roles
# Gives access to the service container.
from . import services

# The group of reference routes; every URL starts with /api.
bp = Blueprint("meta", __name__, url_prefix="/api")


# GET /api/system/status: platform health, for administrators only.
@bp.get("/system/status")
@require_roles(Role.ADMIN)
def system_status():
    # The service returns the health numbers as a dictionary, which is sent as JSON.
    return jsonify(services().system.status())


# GET /api/meta: the reference lists, for any signed-in user.
@bp.get("/meta")
@require_roles()
def meta():
    # The settings object, used for the minimum cycle count and the upload size limit.
    settings = services().settings
    # Build the whole answer as one JSON object.
    return jsonify({
        # The data dictionary: the 21 sensors (the telemetry chart offers them) and the 3 operating settings that
        # describe the flight condition (the upload form explains them), each as {key, symbol, name, unit}.
        "sensors": [_describe(s) for s in SENSORS],
        # The operating settings, in the same shape.
        "operatingSettings": [_describe(s) for s in OPERATING_SETTINGS],
        # list(...) turns each tuple into a JSON list.
        "maintenanceActions": list(MAINTENANCE_ACTIONS), "roles": list(ROLE_VALUES),
        # The risk levels and the disclaimer.
        "riskLevels": list(RISK_VALUES), "disclaimer": DISCLAIMER,
        # True when the language model is configured, so the frontend can say so.
        "languageModelExplanations": services().explanations.enabled,
        # The text used when no sensor stands out, and the minimum cycles needed for an assessment.
        "noSignificantFactor": NO_SIGNIFICANT_FACTOR, "minCyclesForAnalysis": settings.min_cycles_for_analysis,
        # The rules the upload form shows: the required columns, the supported fleet groups and the size limit.
        "batchUpload": {"requiredColumns": list(FILE_COLUMNS), "supportedSubsets": list(SUPPORTED_SUBSETS),
                        "maxUploadMb": settings.max_upload_mb},
    })


# One column of the data dictionary as JSON: internal key, file column name (symbol), readable name and unit.
def _describe(column: Measurement) -> dict:
    # A small dictionary that becomes one JSON object, for example {"symbol": "Mach", "name": "Flight Mach number"...}.
    return {"key": column.key, "symbol": column.symbol, "name": column.name, "unit": column.unit}
