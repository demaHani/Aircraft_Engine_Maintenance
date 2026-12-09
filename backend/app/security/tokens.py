# Creates the signed sign-in token after a successful login, and checks the token on later requests.
# A JWT has three parts: header.payload.signature. The signature uses SECRET_KEY, so nobody can change the payload without the key.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `timedelta` is a length of time; here it holds the token lifetime.
from datetime import timedelta

# PyJWT, the library that creates and checks JSON Web Tokens.
import jwt

# new_id gives a unique id for each token; utc_now gives the current time.
from ..clock import new_id, utc_now
# The error raised when a token is missing, expired or invalid.
from ..errors import AuthenticationError


# Creates tokens and checks them. One instance is created by the container.
class TokenService:
    # Runs once when the container is built: remembers the secret and the lifetime.
    def __init__(self, secret_key: str, ttl_minutes: int):
        # The secret used to sign and check every token. It must stay private.
        self._secret = secret_key
        # Convert the lifetime in minutes into a timedelta, so it can be added to a time.
        self._ttl = timedelta(minutes=ttl_minutes)

    # Creates a new token for a user who has just signed in.
    def issue(self, user_id: str, role: str) -> str:
        """A new signed token for this user; it travels in the sign-in cookie (security/session_cookie.py)."""
        # The current moment, the moment the token expires, and the payload (the facts stored inside the token).
        now = utc_now()
        # The expiry time: now plus the configured lifetime.
        exp = now + self._ttl
        # The payload holds: sub (user id), role, iat (issued at), exp (expiry), jti (a unique token id).
        # "jti" is a fresh random id, so every token can be revoked on its own at sign-out.
        payload = {"sub": user_id, "role": role, "iat": now, "exp": exp, "jti": new_id()}
        # jwt.encode signs the payload with the secret (HS256) and returns the token text.
        return jwt.encode(payload, self._secret, algorithm="HS256")

    # Checks a token from a request and returns its contents.
    def verify(self, token: str) -> dict:
        """The token's payload if the signature is valid and it has not expired; otherwise a 401 error."""
        # try: any problem with the token raises an error, which is converted below into a readable 401.
        try:
            # jwt.decode checks the signature with the same secret, checks the expiry, and returns the payload.
            # algorithms=["HS256"] accepts only this method, which blocks algorithm-switching tricks.
            # options={"require": [...]} refuses tokens that lack the expiry, the subject or the token id.
            return jwt.decode(token, self._secret, algorithms=["HS256"], options={"require": ["exp", "sub", "jti"]})
        # The token was valid, but its expiry time has passed.
        except jwt.ExpiredSignatureError as exc:
            # `from exc` keeps the original error for the developers' log.
            raise AuthenticationError("Your session has expired. Please sign in again.") from exc
        # Any other token problem: broken, edited, or signed with another key.
        except jwt.PyJWTError as exc:  # tampered, malformed or signed with another key
            # Show a readable 401 message to the user.
            raise AuthenticationError("Invalid authentication token.") from exc
