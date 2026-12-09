# Error types the backend can report on purpose, and the single JSON shape every error answer uses.
# Services raise these; register_error_handlers() (called by app/__init__.py) turns them into HTTP answers.

# Lets type hints use the modern `X | None` form on any Python 3 version.
from __future__ import annotations

# The standard logging library: writes messages to the console or a log file, with a level such as INFO or ERROR.
import logging

# Flask is the web framework. `current_app` is the app handling the current request. `jsonify` builds a JSON answer.
from flask import Flask, current_app, jsonify
# HTTPException is the base class of the standard HTTP errors Flask raises itself, such as 404 or 405.
from werkzeug.exceptions import HTTPException

# A logger named after this module ("app.errors"), so each log line shows where it came from.
log = logging.getLogger(__name__)

# The generic sentence shown to users when something unexpected breaks. The real details go only to the log.
UNEXPECTED_ERROR = "An unexpected server error occurred. The details were written to the server log."


# The base class of every error the backend raises on purpose. `Exception` is Python's standard error base class.
class AppError(Exception):
    """An error whose message is written for end users (never raw exception text)."""
    # Default HTTP status for this kind of error; 500 means "server error". Subclasses override it.
    status = 500
    # Default short machine-readable code, sent to the browser in the JSON answer.
    code = "internal_error"

    # Runs when an error is created, for example AppError("Name is required."). Keyword-only `details` is optional.
    def __init__(self, message: str, *, details: dict | None = None):
        # Pass the message to Python's own Exception, so str(error) also gives the text.
        super().__init__(message)
        # Keep the text that the user should see.
        self.message = message
        # Optional extra data, for example the list of CSV problems. `or {}` replaces None with an empty dictionary.
        self.details = details or {}


# Each subclass only sets its HTTP status and its machine-readable code.
# `status, code = 422, "validation_error"` assigns both names in one line (a tuple assignment).
class ValidationError(AppError):
    # 422 = "the request is understood, but its content is invalid", for example a missing field.
    status, code = 422, "validation_error"


# Raised when the sign-in is missing or not valid.
class AuthenticationError(AppError):
    # 401 = "not signed in, or the sign-in is not valid".
    status, code = 401, "authentication_failed"


# Raised when the person is signed in but their role is not allowed to do the action.
class PermissionDenied(AppError):
    # 403 = "signed in, but this role may not do this".
    status, code = 403, "forbidden"


# Raised when the thing asked for does not exist.
class NotFound(AppError):
    # 404 = "the thing asked for does not exist".
    status, code = 404, "not_found"


# Raised when the request clashes with the current state, for example a username that already exists.
class Conflict(AppError):
    # 409 = "the request clashes with the current state".
    status, code = 409, "conflict"


# Raised when an account is temporarily locked after too many wrong passwords.
class AccountLocked(AppError):
    # 423 = "locked".
    status, code = 423, "account_locked"


# Raised when an engine has too few recorded flight cycles to be assessed.
class InsufficientData(AppError):
    # 409 with its own code, so the frontend can show a specific message.
    status, code = 409, "insufficient_data"


# Raised when the AI engine cannot produce a result.
class AnalysisUnavailable(AppError):
    """The AI engine could not produce a result."""
    # 503 = "temporarily unavailable": the AI models could not run.
    status, code = 503, "analysis_unavailable"


# Raised when the optional language model cannot write an explanation.
class ExplanationUnavailable(AppError):
    """The language model could not write an explanation; the analysis keeps its built-in wording."""
    # 503 as well: the optional language-model service is not reachable right now.
    status, code = 503, "explanation_unavailable"


# Chooses the text that may be shown to a user for any exception.
def public_message(exc: BaseException) -> str:
    """Text that is safe to show a user: AppError messages are, anything else is replaced by a generic one."""
    # isinstance(x, Class) asks whether x is an object of that class (or a subclass of it).
    # The conditional expression `a if condition else b` gives a when the condition is true, otherwise b.
    return exc.message if isinstance(exc, AppError) else UNEXPECTED_ERROR


# The leading underscore marks this helper as private to this file.
def _body(code: str, message: str, details: dict | None = None):
    """The one JSON error shape used by every error answer."""
    # Build {"error": {"code": ..., "message": ..., "details": {...}}} and turn it into a JSON response.
    return jsonify({"error": {"code": code, "message": message, "details": details or {}}})


# Connects each kind of error to the function that builds its answer. Called once by create_app().
def register_error_handlers(app: Flask) -> None:
    """Connect each kind of error to the function that turns it into a JSON answer."""
    # The decorator tells Flask: when an AppError (or any subclass of it) is raised, call the function below.
    @app.errorhandler(AppError)
    def _app_error(err: AppError):
        # Return the JSON body together with the HTTP status, as a tuple (body, status).
        return _body(err.code, err.message, err.details), err.status

    # Flask's own "page not found" error, for example a URL that no route matches.
    @app.errorhandler(404)
    def _not_found(_):  # the underscore is a name for "received but not used"
        # Same JSON shape, status 404.
        return _body("not_found", "Resource not found."), 404

    # Flask's "method not allowed" error, for example a GET on a route that only accepts POST.
    @app.errorhandler(405)
    def _method(_):
        # Same JSON shape, status 405.
        return _body("method_not_allowed", "Method not allowed."), 405

    # Raised by Flask itself when an upload is larger than MAX_CONTENT_LENGTH.
    @app.errorhandler(413)
    def _too_large(_):
        # Read the configured limit from the container, so the message shows the real size.
        limit_mb = current_app.extensions["aeroguard"].settings.max_upload_mb
        # An f-string: the {limit_mb} inside the text is replaced by the number.
        return _body("file_too_large", f"The upload is larger than the {limit_mb} MB limit."), 413

    # Any other standard HTTP error raised by Flask or Werkzeug.
    @app.errorhandler(HTTPException)
    def _http(err: HTTPException):
        # Use the error's own description when it has one, otherwise its name.
        # `err.code or 400`: the HTTP number of the error, or 400 when it has none.
        return _body("http_error", err.description or err.name), err.code or 400

    # Last safety net for bugs: any other exception ends up here.
    @app.errorhandler(Exception)
    def _unhandled(err: Exception):
        # log.exception writes the message and the full traceback (the path through the code that failed) to the log.
        log.exception("Unhandled error")
        # The browser gets only the generic sentence, never the internal details.
        return _body("internal_error", UNEXPECTED_ERROR), 500
