# Fixed starting values: the maintenance action choices and the two default alert rules every installation begins with.

# Lets type hints use modern syntax on any Python 3 version. This file has no hints, but the rule is kept everywhere.
from __future__ import annotations

# A tuple (a fixed list) of the allowed maintenance action texts. Tuples cannot be changed, which suits a fixed list.
MAINTENANCE_ACTIONS = (
    "Visual inspection performed",       # first choice shown in the drop-down
    "Sensor condition reviewed",         # a choice for reviewing the sensor data
    "Component inspected",               # a choice for inspecting a named component
    "Maintenance review initiated",      # a choice for starting a maintenance review
    "Borescope inspection performed",    # a camera inspection inside the engine
    "Filter condition inspected",        # a choice for checking the filters
)

# Initial alert rules. Administrators can change thresholds, recipients and the enabled state in the user interface.
# rule_type is one of: health_below, rul_below, risk_at_least, anomaly_detected (see services/alert_service.py).
# A tuple of two dictionaries; each dictionary holds the fields of one row of the alert_rules table.
DEFAULT_ALERT_RULES = (
    # Rule 1: raise an alert when the Health Score is below 35. `threshold` is the number it is compared against.
    {"name": "Health Score below 35", "rule_type": "health_below", "threshold": 35.0, "min_risk": None,
     "severity": "High", "recipient_roles": ["engineer", "supervisor"]},
    # Rule 2: raise an alert when the risk is Critical. `min_risk` is the lowest risk that fires it; no threshold is needed.
    {"name": "Critical risk classification", "rule_type": "risk_at_least", "threshold": None, "min_risk": "Critical",
     "severity": "Critical", "recipient_roles": ["engineer", "supervisor"]},
)
