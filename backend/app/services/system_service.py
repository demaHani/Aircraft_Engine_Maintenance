# Platform status for administrators: tells whether the database, the AI models, the language model, e-mail and the record counts are working.
# Shown on the Platform Status card. Read-only.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# The AI runner contract, used to ask whether the models are ready.
from ..ai.types import ModelRunner
# The settings object (for the Groq key).
from ..config import Settings
# The database object, used for a trivial health query.
from ..db.database import Database
# The e-mail channel contract, used to ask whether e-mail is switched on.
from ..notifications.channels import EmailChannel
# The repositories used for the record counts.
from ..repositories.analyses import AnalysisRepository
# The batch repository: counts uploaded batches.
from ..repositories.batches import BatchRepository
# The engine repository: counts engines and readings.
from ..repositories.engines import EngineRepository
# The user repository: counts accounts.
from ..repositories.users import UserRepository


# The status service. Created once by container.py.
class SystemService:
    # Receives everything it reports on.
    def __init__(self, db: Database, runner: ModelRunner, email: EmailChannel, settings: Settings,
                 users: UserRepository, engines: EngineRepository, batches: BatchRepository,
                 analyses: AnalysisRepository):
        # Keep the database, the AI runner, the e-mail channel and the settings.
        self._db, self._runner, self._email, self._s = db, runner, email, settings
        # Keep the repositories used for the counts.
        self._users, self._engines, self._batches, self._analyses = users, engines, batches, analyses

    # True when the database answers a trivial query. Any error means "not ok".
    def _database_ok(self) -> bool:
        # Try a query that always succeeds when the database works.
        try:
            # Run the trivial query; its result is not needed.
            self._db.query_one("SELECT 1 AS ok")
            # No error: the database is ok.
            return True
        # Any error at all means the database is not usable.
        except Exception:
            # Report it as not ok.
            return False

    # Builds the status dictionary shown on the administrator's card.
    def status(self) -> dict:
        """For administrators. Loading the AI models on first call is intentional: it proves they work."""
        # Assemble every status value into one dictionary.
        return {
            # "ok" or "unavailable".
            "database": "ok" if self._database_ok() else "unavailable",
            # is_ready() loads the model files the first time; a failure means "unavailable".
            "aiEngine": "ready" if self._runner.is_ready() else "unavailable",
            # The name of the model combination in use.
            "modelVersion": self._runner.version,
            # Groq when a key is set, otherwise the built-in wording.
            "narrator": "groq" if self._s.groq_api_key else "template",
            # SMTP when e-mail is switched on, otherwise disabled.
            "email": "smtp" if self._email.enabled else "disabled",
            # Record counts for the card.
            "counts": {"users": self._users.count(), "engines": self._engines.count(),
                       "observations": self._engines.readings_count(), "batches": self._batches.count(),
                       "assessments": self._analyses.count()},
        }
