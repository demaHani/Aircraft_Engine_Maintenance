# Application factory: builds the whole backend (settings, services, database, routes, security checks and headers) and
# returns the Flask app.
# Called by wsgi.py, manage.py and the tests. The tests pass fakes (database, AI runner, e-mail) into the same function.

# Lets the type hints in this file use the modern `X | None` form on any Python 3 version.
from __future__ import annotations

# Standard library: `logging` writes program messages (INFO, WARNING, ERROR) to the console.
import logging
# `Path` represents a file-system location; it is used for the built frontend folder.
from pathlib import Path

# Flask is the web framework. `jsonify` builds a JSON answer, `send_from_directory` sends a file from a folder.
from flask import Flask, jsonify, send_from_directory

# Contracts (interfaces) for the AI runner and the language-model writer. Used here only as type hints.
from .ai.types import ModelRunner, Narrator
# Returns the list of route groups (blueprints) that must be registered on the app.
from .api import all_blueprints
# The Settings class: holds every configuration value read from the environment.
from .config import Settings
# Function that wires every repository and service together and returns the container.
from .container import build_container
# The Database contract. Used only as a type hint, so the real class is not needed here.
from .db.database import Database
# Function that connects the JSON error handlers to the app.
from .errors import register_error_handlers
# The check that refuses change requests not sent by the AeroGuard app (cross-site request forgery).
from .security.session_cookie import refuse_cross_site_changes
# The TaskRunner contract (runs background work). Used only as a type hint.
from .services.processing import TaskRunner

# Content-Security-Policy for HTML pages. Each `;` separates one rule; Python joins the three lines into one string.
# Rules: scripts only from this site; styles and fonts also from Google Fonts; images from this site, data: and blob:.
FRONTEND_CSP = ("default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; "
                "font-src 'self' https://fonts.gstatic.com; img-src 'self' data: blob:; connect-src 'self'; "
                "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")
# Content-Security-Policy for API answers (JSON, PDF). They never need to load anything, so everything is blocked.
API_CSP = "default-src 'none'; frame-ancestors 'none'"


# The factory function. Every argument after `*` is keyword-only; tests use them to plug in fakes.
def create_app(settings: Settings | None = None, *, db: Database | None = None, runner: ModelRunner | None = None,
               language_model: Narrator | None = None, tasks: TaskRunner | None = None) -> Flask:
    """Build the app on a ready database. Starting never imports data, runs analyses or loads the AI models."""
    # `a or b` gives a when it is set, otherwise b. Production passes no settings, so the environment is read.
    settings = settings or Settings.from_env()
    # Stop with an error if the configuration is unsafe, for example when no real secret key is set.
    settings.validate()
    # Configure logging: show INFO and more serious messages, each with time, level, logger name and text.
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    # Create the Flask application. `__name__` tells Flask which package it belongs to, so it can find files.
    app = Flask(__name__, static_folder=None)  # static_folder=None: no automatic /static folder; files are served explicitly
    # Largest accepted request body: the largest allowed CSV plus 1 MB (1024 * 1024 bytes) of room for the form envelope.
    app.config["MAX_CONTENT_LENGTH"] = settings.max_upload_bytes + 1024 * 1024
    # Keep JSON keys in the order the code wrote them, which makes the answers easier to read.
    app.json.sort_keys = False

    # Build every repository and service once. They are kept for the life of the app and shared by all requests.
    container = build_container(settings, db=db, runner=runner, language_model=language_model, tasks=tasks)
    # Prepare the database: create or update tables, add default alert rules, and recover work a restart interrupted.
    container.initialize()
    # Store the container on the app, so route functions can reach it (see api/__init__.py, services()).
    app.extensions["aeroguard"] = container

    # Attach the error handlers first, so every later error is also answered in the JSON shape.
    register_error_handlers(app)
    # Before any route runs, refuse a change request that does not carry the AeroGuard app's header.
    app.before_request(refuse_cross_site_changes)
    # Loop over every route group and register it on the app (/api/auth, /api/users, /api/engines, ...).
    for blueprint in all_blueprints():
        # Connect this group of URLs to the app.
        app.register_blueprint(blueprint)
    # Attach the browser-security headers to every response.
    _add_security_headers(app)
    # Only when a built frontend folder is configured, serve the web app from Flask as well.
    if settings.frontend_dist:
        # Register the routes that serve the built React files.
        _serve_frontend(app, settings.frontend_dist)
    # Hand the finished app back to the caller (wsgi.py, the tests, or manage.py).
    return app


# Adds the security headers. The leading underscore means "private to this file".
def _add_security_headers(app: Flask) -> None:
    """Attach browser-security headers to every response (setdefault: only when a route has not set the header)."""
    # `@app.after_request` registers the function below so Flask runs it after every request has been handled.
    @app.after_request
    def headers(response):
        # setdefault(name, value) sets a header only if it is not already set, so a route can override it.
        response.headers.setdefault("X-Content-Type-Options", "nosniff")  # the browser must trust the declared file type
        # The page may not be shown inside another site's frame (protects against click-jacking).
        response.headers.setdefault("X-Frame-Options", "DENY")
        # Do not send our own web address to other sites when a link is followed.
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        # HTML pages get the web-page policy; everything else (JSON, PDF) gets the strict API policy.
        response.headers.setdefault("Content-Security-Policy", FRONTEND_CSP if response.mimetype == "text/html" else API_CSP)
        # JSON answers can hold personal data, so browsers and proxies must not keep a copy.
        if response.mimetype == "application/json":
            # no-store: never cache this answer anywhere.
            response.headers.setdefault("Cache-Control", "no-store")
        # Flask sends this response object on to the browser, so it must be returned.
        return response


# Makes Flask serve the built React app (the files produced by `npm run build`).
def _serve_frontend(app: Flask, dist: Path) -> None:
    """Serve the built single-page app; unknown non-API paths fall back to index.html."""
    # Two URL rules on one function: the root "/" and any other path. `defaults={"path": ""}` gives `path` an empty value for "/".
    @app.get("/", defaults={"path": ""})
    # `<path:path>` captures the rest of the address, for example "assets/app.js", into the variable `path`.
    @app.get("/<path:path>")
    def spa(path: str):
        # An unknown API address must stay a JSON 404 and never return the web page.
        if path.startswith("api/"):
            # Build the same JSON error shape as errors.py and answer with status 404.
            return jsonify({"error": {"code": "not_found", "message": "Resource not found.", "details": {}}}), 404
        # The full file-system path that the request points to, inside the dist folder.
        target = dist / path
        # Serve a real built file (script, style, image) only when it is inside the dist folder.
        # `.resolve()` makes an absolute path with "../" removed, so a path-traversal attempt is caught by the check below.
        if path and target.is_file() and dist.resolve() in target.resolve().parents:
            # Send that file to the browser.
            return send_from_directory(dist, path)
        # Any other address returns index.html; React then shows the page that matches the address.
        return send_from_directory(dist, "index.html")
