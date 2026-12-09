# The rule layer: turns the two raw model outputs (remaining life and the anomaly flag) into the Health Score and the risk level.
# Kept apart from the models so the thresholds can be tuned without retraining. Formulas follow the AI team's notebook exactly.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `dataclass` writes the constructor for RiskThresholds below.
from dataclasses import dataclass

# The risk levels Low, Medium, High, Critical.
from .enums import RiskLevel

# The largest RUL the model is trained to predict. Any larger value counts as this cap.
RUL_CAP = 125.0
# The weight of the RUL part in the Health Score: 70 %.
RUL_WEIGHT = 0.7       # 70 % of the Health Score comes from remaining life...
# The weight of the anomaly part: 30 %. 0.7 + 0.3 = 1.0, so the score stays within 0 to 100.
ANOMALY_WEIGHT = 0.3   # ...and 30 % from whether the behaviour looks normal


# The limits used to decide the risk level. frozen=True so the defaults cannot be changed by accident.
@dataclass(frozen=True)
class RiskThresholds:
    """The tunable limits of classify_risk(); change them here without retraining any model."""
    critical_rul: float = 20     # remaining life at or below this value is Critical
    critical_health: float = 30  # a Health Score below this value is Critical
    high_rul: float = 50         # remaining life at or below this value is High
    high_health: float = 60      # a Health Score below this value is High
    medium_rul: float = 80       # remaining life at or below this value is Medium
    medium_health: float = 80    # a Health Score below this value is Medium


# The thresholds the system uses unless told otherwise.
DEFAULT_THRESHOLDS = RiskThresholds()


# Limits a number to a range: clamp(150, 0, 100) returns 100, and clamp(-3, 0, 100) returns 0.
def clamp(value: float, low: float, high: float) -> float:
    """Keep a value inside [low, high]."""
    # min(high, value) caps the top end; max(low, ...) lifts the bottom end.
    return max(low, min(high, value))


# Converts remaining cycles to a percentage of the 125-cycle cap, kept between 0 and 100.
def rul_score(rul: float) -> float:
    """RUL as a 0-100 percentage of the 125-cycle cap."""
    # rul / RUL_CAP is a fraction; * 100 turns it into a percentage; clamp keeps the result in range.
    return clamp(rul / RUL_CAP * 100.0, 0.0, 100.0)


# Combines the remaining life and the anomaly flag into the Health Score.
def health_score(rul: float, anomaly_flag: int) -> float:
    """Weighted Health Score, rounded to 2 decimals."""
    # An anomaly (flag 1) gives this part 0 points; normal behaviour gives it 100 points.
    # `x if condition else y` picks the first value when the condition is true, otherwise the second.
    anomaly_component = 0.0 if anomaly_flag else 100.0
    # 70 % of the RUL score plus 30 % of the anomaly part; round(..., 2) keeps two decimal places.
    return round(RUL_WEIGHT * rul_score(rul) + ANOMALY_WEIGHT * anomaly_component, 2)


# Chooses the risk level. The rules are checked in order, and the first one that matches wins.
def classify_risk(
    rul: float, health: float, anomaly_flag: int, t: RiskThresholds = DEFAULT_THRESHOLDS
) -> RiskLevel:
    """Rules are evaluated in priority order: Critical, High, Medium, Low."""
    # Critical: very little life left, or a very low score. `or` is true when either part is true.
    if rul <= t.critical_rul or health < t.critical_health:
        # Return the Critical level and stop checking.
        return RiskLevel.CRITICAL
    # High: also true when an anomaly was flagged (anomaly_flag == 1).
    if rul <= t.high_rul or health < t.high_health or anomaly_flag == 1:
        # Return the High level and stop checking.
        return RiskLevel.HIGH
    # Medium: a moderate warning level.
    if rul <= t.medium_rul or health < t.medium_health:
        # Return the Medium level and stop checking.
        return RiskLevel.MEDIUM
    # Nothing above matched, so the engine is healthy.
    return RiskLevel.LOW


# The risk level that the Health Score alone points to, using the same Health Score limits as classify_risk() above.
# The interface paints every Health Score in the colour of this level, so a score's colour always agrees with the rules:
# 75 is amber (below the Medium limit of 80), not green. The engine's own risk can still be higher, because its
# remaining life and the anomaly flag also count.
def health_band(health: float, t: RiskThresholds = DEFAULT_THRESHOLDS) -> RiskLevel:
    """Critical below 30, High below 60, Medium below 80, otherwise Low (with the default thresholds)."""
    # A very low score: the Critical colour.
    if health < t.critical_health:
        # Return the Critical level and stop checking.
        return RiskLevel.CRITICAL
    # A low score: the High colour.
    if health < t.high_health:
        # Return the High level and stop checking.
        return RiskLevel.HIGH
    # A moderate score: the Medium colour.
    if health < t.medium_health:
        # Return the Medium level and stop checking.
        return RiskLevel.MEDIUM
    # A good score: the Low colour.
    return RiskLevel.LOW
