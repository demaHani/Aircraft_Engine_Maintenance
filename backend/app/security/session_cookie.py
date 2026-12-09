# The sign-in cookie: how the browser carries the sign-in token, and the check that stops other web sites from using it.
# After a sign-in the token travels in a cookie marked HttpOnly, so no script on the page (not even an injected one) can
# read it; the browser sends it back by itself with every /api request. Because the browser attaches the cookie by
# itself, every request that changes something must also carry the app's own header, which another site cannot add.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `current_app` is the running Flask app (it holds the settings), `request` is the incoming HTTP request, and
# `Response` is the type of an answer.
from flask import Response, current_app, request

# The error answered (403) when a change request lacks the app's header.
from ..errors import PermissionDenied

# The cookie's name in the browser.
COOKIE_NAME = "aeroguard_session"
# Only the API reads the sign-in, so the browser sends the cookie with /api requests only (not with pages or images).
COOKIE_PATH = "/api"
# The header, and its value, that the AeroGuard web app adds to every request (frontend/src/api/client.ts). A page of
# another site may add a custom header only when this server allows it, and this server never does, so a request that
# carries it comes from the app itself.
APP_HEADER, APP_HEADER_VALUE = "X-Requested-With", "AeroGuard"
# The HTTP methods that only read. Every other method (POST, PATCH, ...) changes something and needs the header.
_READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


# Returns the sign-in token the browser sent, or None when it sent none.
def token_from_cookie() -> str | None:
    """The token in this request's sign-in cookie, or None."""
    # request.cookies holds the cookies the browser sent; `or None` turns a missing or empty value into None.
    return request.cookies.get(COOKIE_NAME) or None


# Hands a new sign-in token to the browser.
def set_session_cookie(response: Response, token: str) -> None:
    """Attach the sign-in cookie to this answer."""
    # httponly: scripts cannot read it. samesite="Strict": the browser never sends it with a request that another site
    # starts. No expiry date: the browser forgets it when it closes, and the token inside expires after
    # TOKEN_TTL_MINUTES in any case.
    response.set_cookie(COOKIE_NAME, token, path=COOKIE_PATH, httponly=True, samesite="Strict", secure=_secure())


# Removes the sign-in cookie from the browser.
def clear_session_cookie(response: Response) -> None:
    """Tell the browser to delete the sign-in cookie."""
    # delete_cookie sends the same cookie, empty and already expired; the name and path must match to replace it.
    response.delete_cookie(COOKIE_NAME, path=COOKIE_PATH, httponly=True, samesite="Strict", secure=_secure())


# Runs before every request (registered in app/__init__.py).
def refuse_cross_site_changes() -> None:
    """Refuse (403) a request that may change data when it lacks the app's header.

    This stops cross-site request forgery: a page on another site making a signed-in person's browser send a change
    request to AeroGuard. SameSite=Strict already keeps the cookie off such requests; the header also covers sites
    that browsers count as the same site (other sub-domains of the same domain) and browsers without SameSite.
    """
    # Reading requests are harmless; a change request must carry the header with the app's value.
    if request.method not in _READ_METHODS and request.headers.get(APP_HEADER) != APP_HEADER_VALUE:
        # Refuse before any route runs.
        raise PermissionDenied("This request did not come from the AeroGuard app, so it was refused.")


# Whether the browser may send the cookie over HTTPS only.
def _secure() -> bool:
    # SESSION_COOKIE_SECURE forces it (an HTTPS proxy in front of the app); a request that reached the app over HTTPS
    # gets it anyway. Over plain HTTP (a local installation) a Secure cookie would never be sent back, so it stays off.
    return current_app.extensions["aeroguard"].settings.session_cookie_secure or request.is_secure
