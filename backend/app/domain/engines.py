# Engine identity: the type text, the fleet groups (subsets) the AI models were trained on, and the one function that builds an engine ID.
# NASA C-MAPSS subsets FD001-FD004: FD001 and FD003 have one operating condition, FD002 and FD004 have six.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# The type text stored on every engine row and shown on the engine page. The same text is used for all engines.
ENGINE_TYPE = "Turbofan Engine"

# Operating conditions per C-MAPSS subset (Table 1 of the project report). An operating condition is one flight
# condition: a combination of altitude, Mach number and throttle resolver angle (domain/sensors.py lists all six).
# NASA built the four subsets as steps of difficulty:
#   FD001: 1 condition (sea level), 1 fault mode (HPC degradation)    FD002: 6 conditions, 1 fault mode (HPC)
#   FD003: 1 condition (sea level), 2 fault modes (HPC and fan)       FD004: 6 conditions, 2 fault modes (HPC and fan)
# A fault mode is the component whose wear the simulation grows until the engine fails. The AI models were trained on
# these four subsets only, so they are also the only subsets AeroGuard can assess. Unit numbers restart in every subset,
# so only subset and unit together identify an engine: the demonstration file has 707 engines but 259 unit numbers.
# A dictionary from subset name to number of operating conditions, written out literally so the keys are fixed.
OPERATING_CONDITIONS = {"FD001": 1, "FD002": 6, "FD003": 1, "FD004": 6}
# tuple(dict) gives the dictionary's keys in order: ("FD001", "FD002", "FD003", "FD004").
SUPPORTED_SUBSETS = tuple(OPERATING_CONDITIONS)  # ("FD001", "FD002", "FD003", "FD004") - the dictionary's keys


# Builds the identifier of an engine from its subset and its number.
def engine_id(subset: str, unit: int) -> str:
    """AeroGuard's engine identifier, e.g. FD001_7. The AI team's preprocessing builds the same key."""
    # f"..." is an f-string: {subset} and {unit} are replaced by their values, e.g. "FD001" and 7 give "FD001_7".
    return f"{subset}_{unit}"  # the f-string inserts the values written inside the braces
