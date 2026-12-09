# Sign-in rules: the lockout after repeated failures, the password check, account state, token issue, and sign-out.
# Every later request is also checked here (authenticate_token), so disabling an account or changing a role takes effect at once.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `math.ceil` rounds the remaining lockout time up to whole minutes.
import math
# `datetime` and `timezone` convert the token's expiry timestamp into a readable time.
from datetime import datetime, timezone

# Time helpers: iso (datetime to text), minutes_from_now_iso (the lockout end), now_iso, and utc_now.
from ..clock import iso, minutes_from_now_iso, now_iso, utc_now
# The settings object (lockout minutes, failure limit, ...).
from ..config import Settings
# The errors for a locked account and for a failed sign-in.
from ..errors import AccountLocked, AuthenticationError
# The audit trail repository.
from ..repositories.audit import AuditRepository
# The repositories for failed-sign-in counters and revoked tokens.
from ..repositories.sessions import LoginThrottleRepository, RevokedTokenRepository
# The user repository: reads and updates accounts.
from ..repositories.users import UserRepository
# Password hashing and checking.
from ..security.passwords import hash_password, verify_password
# Token creation and checking.
from ..security.tokens import TokenService
# Writes "1 minute" or "15 minutes" in the lockout message.
from ..wording import plural

# The one message for every wrong-credential case, so nothing reveals which part was wrong.
_GENERIC_FAILURE = "Invalid credentials. Verify your username and password and try again."


# The sign-in service. Created once by container.py.
class AuthService:
    """Sign-in, token checks and sign-out.

    Failed attempts are counted per (username, client). The lock therefore behaves the same for existing and
    unknown usernames (nothing to enumerate), and someone guessing passwords from one place cannot lock the real
    user out everywhere. Signing out revokes the token immediately.
    """

    # Receives the repositories, the token service and the settings.
    def __init__(self, users: UserRepository, throttle: LoginThrottleRepository, revoked: RevokedTokenRepository,
                 audit: AuditRepository, tokens: TokenService, settings: Settings):
        # Keep the repositories, the audit trail, the token service and the settings.
        self._users, self._throttle, self._revoked = users, throttle, revoked
        # Keep the dependencies for later use.
        self._audit, self._tokens, self._s = audit, tokens, settings
        # Used to spend the same time on unknown usernames as on real ones.
        # A fake hash that is checked when the username does not exist, so the timing does not reveal the difference.
        self._dummy_hash = hash_password("not-a-real-password", settings.pbkdf2_iterations)

    # Checks a username and password and returns the user and a new sign-in token.
    def login(self, username: str, password: str, client: str) -> tuple[dict, str]:
        # The lock key is the username in lower case, so "Admin" and "admin" share one counter.
        key = username.strip().lower()
        # Step 1: refuse at once when this username and device is paused.
        self._reject_if_throttled(key, client)
        # Step 2: look up the account, ignoring capitals and surrounding spaces.
        user = self._users.get_by_username(username.strip())
        # Check the password against the real hash, or against the dummy hash when there is no such user.
        # `x if condition else y` picks the real hash when the user exists.
        password_ok = verify_password(password, user["password_hash"] if user else self._dummy_hash)
        # Step 3: an unknown user or a wrong password is a failure.
        if user is None or not password_ok:
            # Count the failure, which may start a pause.
            self._register_failure(key, client, user)
            # Refuse with the generic message.
            raise AuthenticationError(_GENERIC_FAILURE)
        # Step 4: the password was right, so the failure counter is cleared.
        self._throttle.clear(key, client)
        # A disabled account may not sign in; the attempt is recorded in the audit trail.
        if user["status"] != "Active":
            # Audit the blocked attempt.
            self._audit.record("auth.login_blocked_disabled", user, "user", user["id"])
            # Refuse the sign-in.
            raise AuthenticationError("This account has been disabled. Contact a system administrator.")

        # Record the sign-in time, and write the audit event.
        self._users.record_login(user["id"], now_iso())
        # Write the audit entry for a successful sign-in.
        self._audit.record("auth.login", user, "user", user["id"])
        # Return the fresh user row (with the new last-access time) and a signed token for this user and role.
        return self._users.get(user["id"]), self._tokens.issue(user["id"], user["role"])

    # Checks a token on every request and returns the current user.
    def authenticate_token(self, token: str) -> dict:
        """Validate the token and re-check the account on every request, so signing out, disabling an account or
        changing its role takes effect at once."""
        # Check the signature and expiry; raises 401 when the token is invalid.
        claims = self._tokens.verify(token)
        # The token was signed out: refuse it.
        if self._revoked.is_revoked(claims["jti"]):
            # Explain that the user has signed out.
            raise AuthenticationError("You have signed out. Please sign in again.")
        # Read the account now, not what the token remembers, so changes apply immediately.
        user = self._users.get(claims["sub"])
        # The account was deleted, or it is disabled.
        if user is None or user["status"] != "Active":
            # Refuse the request.
            raise AuthenticationError("This account is no longer active.")
        # The role changed since sign-in: the old token no longer matches.
        if user["role"] != claims.get("role"):
            # Ask the user to sign in again.
            raise AuthenticationError("Your role has changed. Please sign in again.")
        # Everything matches: return the current account.
        return user

    # Ends a sign-in by revoking its token, so a copy of the token can never be used again.
    def logout(self, token: str) -> None:
        """Revoke this token. A token that no longer works (expired, broken, or revoked before) needs nothing, so
        signing out always succeeds; the token is revoked even when the account was disabled meanwhile."""
        # Read the token's contents to find its id and its expiry; a token that fails the check cannot be used anyway.
        try:
            # Check the signature and the expiry.
            claims = self._tokens.verify(token)
        # Expired, edited or signed with another key: nothing to revoke.
        except AuthenticationError:
            # Leave without doing anything.
            return
        # Signed out before (for example in another tab): nothing more to do, and no second audit entry.
        if self._revoked.is_revoked(claims["jti"]):
            # Leave without doing anything.
            return
        # Convert the expiry (a Unix timestamp number) into the stored text format.
        expires_at = iso(datetime.fromtimestamp(claims["exp"], timezone.utc))
        # Remember the token id until the token would have expired anyway.
        self._revoked.revoke(claims["jti"], expires_at, now_iso())
        # Record the sign-out in the audit trail, with the account the token belongs to.
        self._audit.record("auth.logout", self._users.get(claims["sub"]), "user", claims["sub"])

    # ------------------------------------------------------------------ helpers
    # Raises AccountLocked when the pause for this username and device has not ended yet.
    def _reject_if_throttled(self, key: str, client: str) -> None:
        # Read the failure counter for this username and device.
        state = self._throttle.get(key, client)
        # Nothing is locked without a counter or without a pause.
        if not state or not state["locked_until"]:
            # No pause: the sign-in may go ahead.
            return
        # The seconds the pause still lasts (zero or less once it has ended).
        remaining = (datetime.fromisoformat(state["locked_until"]) - utc_now()).total_seconds()
        # A lock applies while the pause has not ended.
        if remaining > 0:
            # Refuse with the minutes still to wait, rounded up so the person never comes back too early.
            raise AccountLocked(f"Too many failed sign-in attempts from this device. "
                                f"Try again in {plural(math.ceil(remaining / 60), 'minute')}.")

    # Adds one failure to the counter. When the limit is reached, a pause starts.
    def _register_failure(self, key: str, client: str, user: dict | None) -> None:
        # Read the current counter for this username and device.
        state = self._throttle.get(key, client)
        # One more failure: the previous count plus one (zero when there was no earlier record).
        failures, locked_until = (state["failures"] if state else 0) + 1, None
        # When the limit is reached, reset the count and set the end of the pause.
        if failures >= self._s.max_failed_logins:
            # Reset the count to zero and calculate when the pause ends.
            failures, locked_until = 0, minutes_from_now_iso(self._s.lockout_minutes)
            # Audit the lockout. `user` may be None for an unknown username, so its id is then empty.
            self._audit.record("auth.login_throttled", user, "user", user["id"] if user else None,
                               {"username": key, "client": client})
        # Save the new counter (and the pause end, if one was set).
        self._throttle.save(key, client, failures, locked_until, now_iso())
