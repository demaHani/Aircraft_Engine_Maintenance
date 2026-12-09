# Small record types describing what happened to each engine during a batch or fleet run, and the running totals of the whole run.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `dataclass` writes the constructors; `field` gives a mutable default such as an empty list.
from dataclasses import dataclass, field

# The per-engine outcome statuses, and the risk-level names.
from ..domain.batches import EngineResultStatus
# The RiskLevel enum: the four risk levels.
from ..domain.enums import RiskLevel

# The risk texts that need attention: Critical and High.
ATTENTION_RISKS = (RiskLevel.CRITICAL.value, RiskLevel.HIGH.value)


# What happened to one engine. Read-only once created.
@dataclass(frozen=True)
class EngineOutcome:
    """What happened when one engine was analysed."""
    engine_id: str                  # which engine
    status: EngineResultStatus      # ANALYZED, FAILED or INSUFFICIENT_DATA
    started_at: str                 # when its analysis started
    completed_at: str               # when its analysis finished
    analysis: dict | None = None    # the saved assessment, when there is one
    alerts: tuple[dict, ...] = ()   # the new alerts raised by it
    message: str | None = None      # user-facing reason when no assessment was saved


# The totals of a whole run. These change while the run goes on, so this object is not read-only.
@dataclass
class RunSummary:
    analyzed: int = 0       # engines analysed successfully
    failed: int = 0         # engines whose analysis failed
    insufficient: int = 0   # engines with too little data to assess
    new_alerts: int = 0     # alerts raised by this run
    # A list of (engine id, risk) pairs for the engines that need attention. field(...) gives each object its own list.
    attention: list[tuple[str, str]] = field(default_factory=list)  # (engine id, risk) for High or Critical
    first_error: str | None = None  # the first failure reason, shown in the summary

    # Adds one engine's outcome to the totals.
    def add(self, outcome: EngineOutcome) -> None:
        """Count one engine's outcome into the totals."""
        # An analysed engine: count it, count its alerts, and note it if it needs attention.
        if outcome.status is EngineResultStatus.ANALYZED:
            # One more analysed engine.
            self.analyzed += 1
            # Add this engine's new alerts to the run's total.
            self.new_alerts += len(outcome.alerts)
            # High or Critical risk: remember the engine for the attention list.
            if outcome.analysis["risk"] in ATTENTION_RISKS:
                # Store the engine id and its risk text.
                self.attention.append((outcome.engine_id, outcome.analysis["risk"]))
        # A failed engine: count it, and remember only the first reason.
        elif outcome.status is EngineResultStatus.FAILED:
            # One more failed engine.
            self.failed += 1
            # Keep the first reason for the summary; `or` keeps the existing one when it is already set.
            self.first_error = self.first_error or outcome.message  # keep the first reason for the summary
        # Anything else is "insufficient data".
        else:
            # One more engine with too little data.
            self.insufficient += 1
