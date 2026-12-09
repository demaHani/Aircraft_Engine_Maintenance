# Maps each risk level to one fixed maintenance action (its label, timeframe and instruction), and holds the decision-support disclaimer.
# The language model may rephrase these actions but never chooses them.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `dataclass` writes the constructor for the small ActionTier record below.
from dataclasses import dataclass

# The risk levels, imported from the vocabulary file in the same folder (the leading dot means "this package").
from .enums import RiskLevel


# @dataclass(frozen=True): a record with three text fields that cannot be changed after it is created.
@dataclass(frozen=True)
class ActionTier:
    label: str        # short headline shown on cards, for example "Prioritize maintenance inspection"
    timeframe: str    # when to act
    instruction: str  # one-sentence instruction used in the explanation


# The table: risk level -> the fixed action for it. The annotation says the keys are RiskLevel and the values are ActionTier.
ACTION_TIERS: dict[RiskLevel, ActionTier] = {
    # Each entry: RiskLevel.X: ActionTier(label, timeframe, instruction). The arguments are positional, in the order of the fields.
    RiskLevel.CRITICAL: ActionTier(
        "Immediate engineering inspection required",
        "before the next flight",
        "Request a qualified engineering inspection before the engine is returned to service.",
    ),
    # The High action.
    RiskLevel.HIGH: ActionTier(
        "Prioritize maintenance inspection",
        "within the next 5 to 10 flight cycles",
        "Schedule a maintenance inspection and monitor the engine closely until then.",
    ),
    # The Medium action.
    RiskLevel.MEDIUM: ActionTier(
        "Increase monitoring frequency",
        "at the next scheduled maintenance interval",
        "Analyse this engine more often and review it at the next scheduled interval.",
    ),
    # The Low action: no extra step beyond routine monitoring.
    RiskLevel.LOW: ActionTier(
        "Continue routine monitoring",
        "on the standard monitoring schedule",
        "No action is needed beyond the normal monitoring schedule.",
    ),
}


# Looks up the fixed action for a risk level.
def tier_for(risk: RiskLevel) -> ActionTier:
    """The fixed action for a risk level."""
    # A plain dictionary lookup: returns the ActionTier stored under this key.
    return ACTION_TIERS[risk]


# The disclaimer, shown once per page and once per report.
# Parentheses around several string pieces join them into one long text (Python joins neighbouring string pieces).
DISCLAIMER = (
    "AeroGuard supports maintenance professionals with data-driven engine health insights, risk assessments, "
    "and predictive analysis. It complements engineering expertise and supports informed maintenance planning; "
    "it does not replace professional judgment or approved aviation maintenance procedures."
)
