# The @require_roles decorator: checks the sign-in and the role before any protected route runs. Roles are enforced on the server.
# Usage: @require_roles() = any signed-in user; @require_roles(Role.ADMIN) = administrators only.
# The sign-in token arrives in the browser's HttpOnly sign-in cookie (security/session_cookie.py).

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `wraps` copies the name and documentation of the original function onto the wrapper, so Flask can tell routes apart.
from functools import wraps
# `Callable` is the type hint for "something that can be called", such as a function.
from typing import Callable

# `current_app` is the running Flask app; `g` is per-request storage.
from flask import current_app, g

# The Role enum (engineer, supervisor, admin).
from ..domain.enums import Role
# The errors raised when the sign-in is missing or the role is not allowed.
from ..errors import AuthenticationError, PermissionDenied
# Reads the sign-in token from the cookie the browser sent.
from .session_cookie import token_from_cookie


# Returns the signed-in user that the guard stored for this request.
def current_user() -> dict:
    """The signed-in user of this request (a users row as a dictionary)."""
    # g.current_user was set by the guard before the route function ran.
    return g.current_user


# Builds the decorator. The roles listed are the ones allowed; with no roles, any signed-in user may call the route.
def require_roles(*roles: Role) -> Callable:
    """Require a valid login and (when given) one of the listed roles."""
    # A set of the allowed role texts, for example {"admin"}. Comparing text avoids confusion between enum and text.
    allowed = {r.value for r in roles}  # for example {"admin"}; an empty set means any role

    # The real decorator: receives the route function and returns a protected version of it.
    def decorator(view: Callable) -> Callable:
        # @wraps keeps the route's name and documentation, so Flask can tell the routes apart.
        @wraps(view)
        # The wrapper runs in place of the route. *args and **kwargs pass the route's arguments through unchanged.
        def wrapper(*args, **kwargs):
            # The container holds the AuthService that knows how to check tokens.
            container = current_app.extensions["aeroguard"]
            # Step 1: read the token from the sign-in cookie.
            token = token_from_cookie()
            # No cookie means nobody is signed in on this browser: refuse with 401.
            if token is None:
                # Ask for a sign-in.
                raise AuthenticationError("Authentication required.")
            # Step 2: check the token and the account. This raises a 401 when something is wrong.
            g.current_user = container.auth.authenticate_token(token)
            # Step 3: when a role list was given, the user's role must be in it (otherwise a 403).
            if allowed and g.current_user["role"] not in allowed:
                # Signed in, but the role is not allowed.
                raise PermissionDenied("Your role is not allowed to perform this action.")
            # All checks passed: run the real route function with its original arguments.
            return view(*args, **kwargs)  # all checks passed: run the real route function

        # decorator returns the protected wrapper, which replaces the original route.
        return wrapper

    # require_roles returns the decorator, so `@require_roles(...)` can be placed above a route.
    return decorator
