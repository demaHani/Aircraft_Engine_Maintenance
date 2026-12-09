# Rules for batch statuses: which status may follow which, the final status of a batch, and whether an assessment is current.
# Plain Python with no database or web code, so these rules can be read and tested on their own.

# Lets type hints such as `dict | None` work in the modern form on any Python 3 version.
from __future__ import annotations

# `Enum` is the base class for a fixed list of named values.
from enum import Enum

# The 409 "conflict" error, raised when a status change is not allowed.
from ..errors import Conflict


# A batch's status. Inheriting from `str` too means BatchStatus.UPLOADED == "uploaded" is True.
class BatchStatus(str, Enum):
    # Each line: NAME = "text stored in the database". The comment after it explains the meaning.
    UPLOADED = "uploaded"                      # file received, batch record created
    VALIDATING = "validating"                  # file structure and contents are being checked
    VALIDATION_FAILED = "validation_failed"    # rejected; no observation was imported
    IMPORTING = "importing"                    # valid observations are being stored
    ANALYZING = "analyzing"                    # observations stored; affected engines are being analysed
    COMPLETED = "completed"                    # every engine analysis that could run succeeded
    PARTIALLY_ANALYZED = "partially_analyzed"  # some engine analyses succeeded, others failed
    FAILED = "failed"                          # processing stopped, or no engine analysis succeeded


# Statuses in which work is still running. A restart that finds a batch in one of these marks it failed.
# frozenset(...) makes a set that cannot be changed; the braces { } inside list the statuses.
ACTIVE_STATUSES = frozenset({BatchStatus.UPLOADED, BatchStatus.VALIDATING, BatchStatus.IMPORTING,
                             BatchStatus.ANALYZING})

# The lifecycle table: for each status, the set of statuses it may move to next.
# Key = current status, value = allowed next statuses. The leading underscore marks the table as private to this file.
_TRANSITIONS: dict[BatchStatus, frozenset[BatchStatus]] = {
    # From uploaded, the batch can start validating, or fail immediately.
    BatchStatus.UPLOADED: frozenset({BatchStatus.VALIDATING, BatchStatus.FAILED}),
    # From validating: rejected, imported, or failed.
    BatchStatus.VALIDATING: frozenset({BatchStatus.VALIDATION_FAILED, BatchStatus.IMPORTING, BatchStatus.FAILED}),
    # COMPLETED straight from IMPORTING when the file only repeated observations that were already stored.
    BatchStatus.IMPORTING: frozenset({BatchStatus.ANALYZING, BatchStatus.COMPLETED, BatchStatus.FAILED}),
    # From analyzing: finished completely, finished partly, or failed.
    BatchStatus.ANALYZING: frozenset({BatchStatus.COMPLETED, BatchStatus.PARTIALLY_ANALYZED, BatchStatus.FAILED}),
    # Retrying failed engine analyses goes back into ANALYZING.
    BatchStatus.PARTIALLY_ANALYZED: frozenset({BatchStatus.ANALYZING}),
    # A failed batch can also be retried, which goes back into ANALYZING.
    BatchStatus.FAILED: frozenset({BatchStatus.ANALYZING}),
    # Final statuses: nothing may follow.
    # An empty frozenset() means no next step is allowed.
    BatchStatus.COMPLETED: frozenset(),
    # A rejected file cannot move anywhere either.
    BatchStatus.VALIDATION_FAILED: frozenset(),
}


# Checks a status change and raises Conflict (HTTP 409) when the lifecycle forbids it.
def require_transition(current: str, target: BatchStatus) -> None:
    """Refuse a status change the lifecycle does not allow (for example completed -> analyzing)."""
    # BatchStatus(current) converts the stored text (for example "uploaded") into the matching enum member.
    # `target not in ...` checks whether the wanted next status is in the allowed set.
    if target not in _TRANSITIONS[BatchStatus(current)]:
        # f-string: inserts both names into the message. `.value` gives the plain text of the enum member.
        raise Conflict(f"A batch cannot move from '{current}' to '{target.value}'.")


# Decides the final status once every engine in the batch has an outcome.
def outcome_status(analyzed: int, failed: int) -> BatchStatus:
    """Final status once every affected engine has an outcome."""
    # No failures at all: everything went well.
    if failed == 0:
        # Every engine succeeded, so the batch is completed.
        return BatchStatus.COMPLETED
    # Some failed: partial if at least one engine succeeded, otherwise the whole batch failed.
    # A conditional expression: X if condition else Y.
    return BatchStatus.PARTIALLY_ANALYZED if analyzed else BatchStatus.FAILED


# What happened to one engine inside a batch.
class EngineResultStatus(str, Enum):
    """What happened to one engine of a batch."""
    # New observations were stored, but the analysis has not finished yet.
    PENDING = "pending"                      # new observations stored, analysis not finished yet
    # A new assessment was saved for the engine.
    ANALYZED = "analyzed"                    # a new assessment was saved
    # The analysis failed; the previous assessment is kept and a retry is possible.
    FAILED = "failed"                        # the analysis failed; previous assessment kept, retry available
    # Too few flight cycles are recorded for an assessment.
    INSUFFICIENT_DATA = "insufficient_data"  # too few cycles recorded for an assessment
    # Every observation in the file was already stored, so there was nothing new.
    NO_NEW_DATA = "no_new_data"              # every observation in the file was already stored


# Says whether an engine's latest assessment is up to date with its newest data.
def assessment_state(analysis: dict | None, latest_data: dict | None) -> str:
    """'none', 'current', or 'outdated' when newer data arrived than the latest successful assessment includes."""
    # No assessment exists at all.
    if analysis is None:
        # No saved assessment yet, so there is nothing to be current or outdated.
        return "none"
    # Each assessment records the newest batch it used. If the engine's newest data came in a later batch,
    # the screen and the PDF must warn that the assessment does not include it yet.
    # `analysis.get("batch_id")` reads the key, and returns None when the key is missing.
    if latest_data is not None and analysis.get("batch_id") != latest_data["batch_id"]:
        # The assessment is older than the newest data.
        return "outdated"
    # Otherwise the assessment already includes the newest data.
    return "current"
