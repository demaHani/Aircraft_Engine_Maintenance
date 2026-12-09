# Web addresses for signing in, checking who is signed in, and signing out. The rules themselves live in services/auth_service.py.
# The sign-in token never appears in an answer body: it travels in the HttpOnly sign-in cookie (security/session_cookie.py).

# Blueprint groups the routes; jsonify builds JSON answers; request is the incoming HTTP request.
from flask import Blueprint, jsonify, request

# The error raised for a token that no longer works.
from ..errors import AuthenticationError
# The sign-in cookie: read it, set it, delete it.
from ..security.session_cookie import clear_session_cookie, set_session_cookie, token_from_cookie
# Converts database rows to the JSON shape the browser expects; `ser` is a short alias.
from . import serializers as ser
# Gives access to the service container.
from . import services
# Input helpers: read the JSON body, and read a required text field.
from .validation import json_body, required_text

# The group of sign-in routes; every URL starts with /api/auth.
bp = Blueprint("auth", __name__, url_prefix="/api/auth")


# POST /api/auth/login: no guard, because the caller is not signed in yet.
@bp.post("/login")
def login():
    # Read the JSON body and insist that it is an object.
    data = json_body()
    # Check the username and password. The client address is the device key for the failed-login counter.
    user, token = services().auth.login(required_text(data, "username", "Username"),
                                        required_text(data, "password", "Password"),
                                        client=request.remote_addr or "unknown")
    # Answer with the user (without any secrets).
    response = jsonify({"user": ser.user(user)})
    # The token goes into the sign-in cookie, where page scripts cannot read it.
    set_session_cookie(response, token)
    # Send the answer and the cookie.
    return response


# GET /api/auth/me: who is signed in on this browser. No guard: "nobody" is a normal answer (the sign-in page asks
# when it opens), so it is {"user": null} rather than an error.
@bp.get("/me")
def me():
    # The token in the sign-in cookie, if any.
    token = token_from_cookie()
    # Check the token and the account; a token that no longer works (expired, signed out, account disabled or
    # role changed) means nobody is signed in.
    try:
        # The account behind the token, or None without a cookie.
        user = services().auth.authenticate_token(token) if token else None
    # The token was refused.
    except AuthenticationError:
        # Nobody is signed in.
        user = None
    # Answer with the account, or null.
    response = jsonify({"user": ser.user(user) if user else None})
    # A cookie that no longer works is removed from the browser.
    if token and user is None:
        # Delete the stale cookie.
        clear_session_cookie(response)
    # Send the answer.
    return response


# POST /api/auth/logout: ends the sign-in of this browser. No guard: signing out always succeeds, even when the
# token has already expired, so the browser is never left holding a cookie.
@bp.post("/logout")
def logout():
    # The token in the sign-in cookie, if any.
    token = token_from_cookie()
    # Revoke it, so a copy of it can never be used again.
    if token:
        # The service ignores a token that no longer works.
        services().auth.logout(token)
    # Confirm the sign-out.
    response = jsonify({"ok": True})
    # Remove the cookie from the browser.
    clear_session_cookie(response)
    # Send the answer.
    return response
