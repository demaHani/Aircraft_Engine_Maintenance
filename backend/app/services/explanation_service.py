# Asks the Groq language model to rewrite an analysis's explanation once, then stores the result so nobody pays for it twice.
# The model only phrases results that the AI models and the rule layer already produced; no number, risk or action comes from it.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `logging` records problems with the language model.
import logging
# `threading` gives the lock and the waiting room used to serialise requests.
import threading
# `contextmanager` lets _exclusive be used with `with`.
from contextlib import contextmanager

# Builds the facts for the narrator, and the stored fields from its answer.
from ..ai.explanation import narration_context, wording_fields
# The error the Groq narrator raises on any failure.
from ..ai.groq_narrator import NarrationError
# The source label for Groq wording, the narrative shape, and the narrator contract.
from ..ai.types import LANGUAGE_MODEL_SOURCE, Narrative, Narrator
# The database object, used to group the writes.
from ..db.database import Database
# The errors: the explanation could not be written, and the analysis was not found.
from ..errors import ExplanationUnavailable, NotFound
# The repositories for assessments, the audit trail and engines.
from ..repositories.analyses import AnalysisRepository
# The engine repository: reads the engine's details for the facts.
from ..repositories.audit import AuditRepository
# The audit trail repository.
from ..repositories.engines import EngineRepository

# A logger for this module.
log = logging.getLogger(__name__)
# Messages shown when no model is set up, or when Groq could not answer.
NOT_CONFIGURED = "No language model is configured, so AeroGuard's built-in wording is used."
# Shown when the language model fails for this one request.
UNAVAILABLE = "The language model could not write this explanation right now, so AeroGuard's built-in wording is shown."


# The service that asks Groq for better wording and stores it.
class ExplanationService:
    # Receives the database, the repositories, the audit log, and the language model (None when not configured).
    def __init__(self, db: Database, analyses: AnalysisRepository, engines: EngineRepository, audit: AuditRepository,
                 language_model: Narrator | None):
        # Keep the database, the repositories and the audit trail.
        self._db, self._analyses, self._engines, self._audit = db, analyses, engines, audit
        self._language_model = language_model      # None when no GROQ_API_KEY is set
        self._in_progress: set[str] = set()        # analysis ids whose wording is being written right now
        # A lock with a waiting room, used by _exclusive.
        self._finished = threading.Condition()

    # True when a language model is configured.
    @property
    def enabled(self) -> bool:
        """Whether a language model is configured (sent to the frontend by api/meta.py)."""
        # True when a model object exists.
        return self._language_model is not None

    # Returns the analysis with Groq wording, writing it now if it does not have it yet.
    def explain(self, engine_id: str, analysis_id: str, user: dict) -> dict:
        """The analysis with language-model wording, written now unless it already has it."""
        # Without a model there is nothing to do: refuse with a clear message.
        if self._language_model is None:
            # Explain that the built-in wording stays.
            raise ExplanationUnavailable(NOT_CONFIGURED)
        # Only one request at a time may write this analysis.
        with self._exclusive(analysis_id):
            # Read the stored analysis.
            analysis = self._analyses.get(analysis_id)
            # The analysis must exist and belong to the engine in the URL.
            if analysis is None or analysis["engine_id"] != engine_id:
                # Refuse with 404.
                raise NotFound("Analysis not found.")
            # Already written by Groq (earlier, or by another request): reuse it.
            if analysis["explanation_source"] == LANGUAGE_MODEL_SOURCE:
                return analysis  # already written earlier: no second call
            # Ask Groq for the wording; this raises ExplanationUnavailable on failure.
            narrative = self._narrate(self._language_model, analysis)
            # Save the new wording and the audit record together.
            with self._db.transaction():
                # Store only the wording fields; the numbers are not touched.
                self._analyses.set_wording(analysis_id, wording_fields(narrative, analysis["factors"]))
                # Record who triggered the rewrite and which source wrote it.
                self._audit.record("analysis.explained", user, "analysis", analysis_id, {"source": narrative.source})
            # Return the analysis as read back, now with its new wording.
            return self._analyses.get(analysis_id)

    # Builds the facts from the stored analysis and asks the narrator for wording.
    def _narrate(self, language_model: Narrator, analysis: dict) -> Narrative:
        """Rebuild the facts from the STORED analysis (the models are not run again) and ask the narrator."""
        # The same facts that were used originally, taken from the stored row (no AI run).
        context = narration_context(
            self._engines.get(analysis["engine_id"]), cycle=analysis["cycle"], rul=analysis["rul"],
            health=analysis["health_score"], risk=analysis["risk"], anomaly_flag=analysis["anomaly_flag"],
            factors=analysis["factors"])
        # Try to get the wording from the language model.
        try:
            # Success: return the narrative.
            return language_model.narrate(context)
        # A known failure: log the reason and fall through to the "unavailable" answer.
        except NarrationError as exc:
            # Write a warning with the reason.
            log.warning("Language-model wording for analysis %s unavailable: %s", analysis["id"], exc)
        # Any other failure: also must never break the page.
        except Exception:  # an unexpected reply must never break the page
            # Write the full traceback to the log.
            log.exception("Unexpected language-model error for analysis %s", analysis["id"])
        # Both failure paths end here with the "unavailable" answer.
        raise ExplanationUnavailable(UNAVAILABLE)

    # A context manager: makes sure only one request works on an analysis at a time.
    @contextmanager
    def _exclusive(self, analysis_id: str):
        """One request at a time writes a given analysis's wording; a second one waits and then reuses the result,
        so two people opening the same engine never cause two language-model calls."""
        # Take the lock; while another request is working on this analysis, wait in the waiting room.
        with self._finished:
            # Keep waiting while this analysis is still being written by someone else.
            while analysis_id in self._in_progress:
                # Sleep until another request wakes this one up.
                self._finished.wait()
            # Mark this analysis as being worked on.
            self._in_progress.add(analysis_id)
        # `try` guarantees the cleanup below runs even when the caller fails.
        try:
            # Run the code inside the `with` block.
            yield
        # Whatever happened, clear the mark and wake up the waiting requests.
        finally:
            # Take the lock again to change the shared set safely.
            with self._finished:
                # Remove the mark for this analysis.
                self._in_progress.discard(analysis_id)
                # Wake up any request waiting for this analysis.
                self._finished.notify_all()  # wake up any request waiting for this analysis
