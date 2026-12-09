# Shared helpers for the web layer: how a route reaches the services, and the list of every route group.
# Each route file: a decorator connects a URL to a function, the guard checks the sign-in and role, the function calls one service.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# TYPE_CHECKING is False while the program runs and True only for type-checking tools.
from typing import TYPE_CHECKING

# Blueprint is a named group of routes; current_app is the Flask app that is handling the current request.
from flask import Blueprint, current_app

# This import is seen only by type checkers, so the container module is not loaded at run time (avoids a loop).
if TYPE_CHECKING:
    # The Container type, used only in the return hint of services() below.
    from ..container import Container


# Returns the service container for the current request. Routes use it as services().<name>.
def services() -> "Container":
    """The application's service container (built once in create_app)."""
    # create_app stored the container under the name "aeroguard" in the app's extensions dictionary.
    return current_app.extensions["aeroguard"]


# Returns the list of every route group, so create_app can register them all.
def all_blueprints() -> list[Blueprint]:
    """Every route group, registered on the app by create_app(). Imported inside the function to avoid a loop."""
    # The import is inside the function, so the route modules load only while the app is being built.
    from . import auth, batches, engines, fleet, meta, notifications, users
    # Each module's `bp` (its Blueprint) gathered into one list.
    return [auth.bp, users.bp, engines.bp, fleet.bp, batches.bp, notifications.bp, meta.bp]
