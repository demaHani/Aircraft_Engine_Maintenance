# All adjustable settings in one object (Settings). Values come from environment variables or the root .env file.
# Nothing else in the backend reads environment variables directly; everything receives values from Settings.

# Lets type hints such as `Path | None` be written in the modern form on any Python 3 version.
from __future__ import annotations

# `os` gives access to the operating system; here it provides `os.environ`, the table of environment variables.
import os
# `dataclass` is a decorator that writes the constructor and comparison code for a class that only holds data.
from dataclasses import dataclass
# `Path` is an object for file and folder paths that behaves the same on Windows and Linux.
from pathlib import Path

# `load_dotenv` reads a `.env` text file of NAME=value lines and copies them into the environment.
from dotenv import load_dotenv

# `__file__` is the path of this file (backend/app/config.py). `.resolve()` makes it absolute.
# `.parent` goes to the folder above; `.parent.parent` goes up twice: app/ -> backend/. So BACKEND_ROOT is the backend folder.
BACKEND_ROOT = Path(__file__).resolve().parent.parent
# One more level up from backend/ is the project folder, where the `.env` file lives.
PROJECT_ROOT = BACKEND_ROOT.parent
# Placeholder secret key. validate() refuses to start when it is still in use, so nobody runs with a guessable key.
_INSECURE_DEFAULT_KEY = "change-me-in-production"


# A leading underscore in a name is a convention meaning "private to this file".
def _env_bool(name: str, default: bool) -> bool:
    """Read a yes/no setting: "1", "true", "yes" and "on" (any letter case) mean True."""
    # Look up the environment variable; os.environ.get returns None when it is not set.
    raw = os.environ.get(name)
    # Not set at all: use the default value given by the caller.
    if raw is None:
        # The variable is absent, so the default value is the answer.
        return default
    # Remove surrounding spaces, convert to lower case, and test whether the text is one of the accepted words.
    return raw.strip().lower() in {"1", "true", "yes", "on"}


# `frozen=True` makes instances read-only after creation, so settings cannot change while the app runs.
@dataclass(frozen=True)
class Settings:
    # Each field is written as `name: type = default`. The default is used when the environment does not set the value.

    # --- core / security
    # Key used to sign sign-in tokens. The default is a placeholder that validate() refuses.
    secret_key: str = _INSECURE_DEFAULT_KEY         # signs the sign-in tokens (security/tokens.py)
    # Location of the SQLite database file; by default backend/instance/aeroguard.db.
    database_path: Path = BACKEND_ROOT / "instance" / "aeroguard.db"  # the SQLite database file
    # How long a sign-in lasts, in minutes. 480 minutes = 8 hours.
    token_ttl_minutes: int = 480                    # how long a sign-in lasts (8 hours)
    # True makes the browser send the sign-in cookie over HTTPS only. Set it when an HTTPS proxy serves the app; a
    # request that reaches the app over HTTPS directly gets the flag anyway (security/session_cookie.py).
    session_cookie_secure: bool = False
    # Number of rounds of the password-hashing function. More rounds make guessing slower.
    pbkdf2_iterations: int = 600_000                # password-hashing work factor (security/passwords.py)
    # Wrong sign-in attempts allowed before a pause starts (counted per username and client).
    max_failed_logins: int = 5                      # wrong passwords before a pause...
    # How long that pause lasts, in minutes.
    lockout_minutes: int = 15                       # ...and how long that pause lasts
    # Shortest password accepted when creating or changing an account.
    min_password_length: int = 8
    # Tests set this to True so validate() does not demand a real secret key.
    testing: bool = False                           # True only in automated tests (relaxes validate())

    # --- AI engine files (the AI team's trained models)
    # Path to the trained RUL (remaining useful life) model file.
    rul_model_path: Path = BACKEND_ROOT / "models" / "xgboost_rul_enhanced.joblib"
    # Path to the trained anomaly-detection model file.
    anomaly_model_path: Path = BACKEND_ROOT / "models" / "final_isolation_forest.joblib"
    # An engine needs at least this many recorded flight cycles before it can be assessed.
    min_cycles_for_analysis: int = 5                # engines with fewer cycles are stored but not assessed

    # --- sensor-data batches
    # Largest accepted CSV upload, in megabytes.
    max_upload_mb: int = 50

    # --- Groq (explanations): an optional language model that rewrites the explanation text
    # The secret key for the Groq service. An empty value switches Groq off.
    groq_api_key: str = ""
    # Which Groq model to ask for the wording.
    groq_model: str = "openai/gpt-oss-120b"
    # Web address of the Groq API.
    groq_base_url: str = "https://api.groq.com/openai/v1"
    # Longest time to wait for a Groq answer, in seconds.
    groq_timeout_seconds: float = 25.0

    # --- optional e-mail delivery of alerts (an empty smtp_host switches e-mail off)
    # Mail server address. Empty means no e-mail is sent.
    smtp_host: str = ""
    # Mail server port; 587 is the usual port for STARTTLS.
    smtp_port: int = 587
    # Login name for the mail server.
    smtp_username: str = ""
    # Password for the mail server.
    smtp_password: str = ""
    # The "From" address written on every e-mail.
    smtp_sender: str = "aeroguard@localhost"
    # True means encrypt the connection with STARTTLS before logging in.
    smtp_use_tls: bool = True

    # --- serve the built frontend from Flask (optional; in development the Vite server serves the web pages)
    # Folder with the built React files. None means Flask serves no web pages.
    frontend_dist: Path | None = None

    # @property lets a method be read like a field: settings.max_upload_bytes (no brackets).
    @property
    def max_upload_bytes(self) -> int:
        # 1 megabyte = 1024 kilobytes = 1024 * 1024 bytes.
        return self.max_upload_mb * 1024 * 1024

    # @classmethod receives the class itself (named `cls`) and is called as Settings.from_env().
    @classmethod
    def from_env(cls, env_file: Path = PROJECT_ROOT / ".env") -> "Settings":
        """Build Settings from the environment, falling back to the defaults above for anything not set."""
        # Read the project's root .env file. Variables already in the environment take precedence over it.
        # override=False means: never overwrite a variable that already exists.
        load_dotenv(env_file, override=False)
        # Short alias for os.environ.get, so env("NAME", default) returns the text value or the default.
        env = os.environ.get
        # Read the frontend folder setting first; it needs extra handling below.
        frontend = env("FRONTEND_DIST")
        # Environment values are always text, so numbers are converted with int() or float().
        return cls(
            secret_key=env("SECRET_KEY", _INSECURE_DEFAULT_KEY),
            # Path() turns the text into a Path object.
            database_path=Path(env("DATABASE_PATH", str(cls.database_path))),
            token_ttl_minutes=int(env("TOKEN_TTL_MINUTES", cls.token_ttl_minutes)),
            # A yes/no setting, read by the helper above.
            session_cookie_secure=_env_bool("SESSION_COOKIE_SECURE", False),
            pbkdf2_iterations=int(env("PBKDF2_ITERATIONS", cls.pbkdf2_iterations)),
            max_failed_logins=int(env("MAX_FAILED_LOGINS", cls.max_failed_logins)),
            lockout_minutes=int(env("LOCKOUT_MINUTES", cls.lockout_minutes)),
            min_password_length=int(env("MIN_PASSWORD_LENGTH", cls.min_password_length)),
            rul_model_path=Path(env("RUL_MODEL_PATH", str(cls.rul_model_path))),
            anomaly_model_path=Path(env("ANOMALY_MODEL_PATH", str(cls.anomaly_model_path))),
            max_upload_mb=int(env("MAX_UPLOAD_MB", cls.max_upload_mb)),
            groq_api_key=env("GROQ_API_KEY", ""),
            groq_model=env("GROQ_MODEL", cls.groq_model),
            groq_base_url=env("GROQ_BASE_URL", cls.groq_base_url),
            groq_timeout_seconds=float(env("GROQ_TIMEOUT_SECONDS", cls.groq_timeout_seconds)),
            smtp_host=env("SMTP_HOST", ""),
            smtp_port=int(env("SMTP_PORT", cls.smtp_port)),
            smtp_username=env("SMTP_USERNAME", ""),
            smtp_password=env("SMTP_PASSWORD", ""),
            smtp_sender=env("SMTP_SENDER", cls.smtp_sender),
            # Yes/no settings use the helper above, so "true", "1" and "yes" all work.
            smtp_use_tls=_env_bool("SMTP_USE_TLS", True),
            # Resolved now: a relative path is taken from the folder the server was started in.
            # `x if condition else y` gives x when the condition is true, otherwise y.
            frontend_dist=Path(frontend).resolve() if frontend else None,
        )

    # Checks the settings before the app starts and raises an error if something is unsafe.
    def validate(self) -> None:
        """Refuse to start with an unsafe configuration (outside tests)."""
        # Tests may use a short key, so the checks are skipped when testing is on.
        if self.testing:
            # Leave the method early: no checks run in tests.
            return
        # A short or default key would let an attacker forge sign-in tokens, so the app refuses to start.
        if self.secret_key == _INSECURE_DEFAULT_KEY or len(self.secret_key) < 32:
            # `raise` stops the program and shows this message to whoever runs it.
            raise RuntimeError(
                "SECRET_KEY must be set to a random value of at least 32 characters (see .env.example)."
            )
