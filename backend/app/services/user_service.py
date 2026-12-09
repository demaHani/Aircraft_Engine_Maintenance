# Account management: creating, editing, enabling and disabling users, with every account rule applied before anything is saved.
# The one-time first administrator is also created here (manage.py create-admin), and only while no account exists.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `re` checks text against patterns (regular expressions).
import re

# Time and identifier helpers: a new unique id, and the current time as text.
from ..clock import new_id, now_iso
# The settings object (password length and hashing cost).
from ..config import Settings
# The database object, used to group changes in one transaction.
from ..db.database import Database
# The allowed role texts.
from ..domain.enums import ROLE_VALUES
# The errors: conflicts, missing accounts and invalid input.
from ..errors import Conflict, NotFound, ValidationError
# The repositories for the audit trail and for users.
from ..repositories.audit import AuditRepository
# The user repository: reads and updates accounts.
from ..repositories.users import UserRepository
# Turns a password into a salted hash.
from ..security.passwords import hash_password

# A username: 3 to 32 letters, digits, dots, dashes or underscores. ^ and $ mark the start and the end of the text.
_USERNAME = re.compile(r"^[A-Za-z0-9._-]{3,32}$")
# A simple e-mail shape: something, then @, then something, a dot, and something.
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# The message when someone tries to create a first administrator on an installation that already has accounts.
ACCOUNTS_EXIST = ("Accounts already exist. The initial administrator can only be created on a new installation; "
                  "administrators create every other account in AeroGuard.")


# The user-account service. Created once by container.py.
class UserService:
    # Receives the database, the user repository, the audit log and the settings.
    def __init__(self, db: Database, users: UserRepository, audit: AuditRepository, settings: Settings):
        # Keep each dependency for the methods below.
        self._db, self._users, self._audit, self._s = db, users, audit, settings

    # ------------------------------------------------------------------ queries
    # All accounts, for the administrator's list.
    def list_users(self) -> list[dict]:
        # Read every account, oldest first.
        return self._users.list_all()

    # One account, or a 404 error when it does not exist.
    def get(self, user_id: str) -> dict:
        # Look the account up.
        user = self._users.get(user_id)
        # Not found: refuse with 404.
        if user is None:
            # The account does not exist: refuse with 404.
            raise NotFound("User not found.")
        # Return the account.
        return user

    # True when at least one account exists.
    def has_accounts(self) -> bool:
        # Compare the number of accounts with zero.
        return self._users.count() > 0

    # ------------------------------------------------------------------ commands
    # Creates the very first administrator. Only allowed while the users table is empty.
    def create_initial_admin(self, *, name: str, username: str, password: str) -> dict:
        """One-time setup (`python manage.py create-admin`): only possible while no account exists at all."""
        # The check and the insert happen in one transaction, so two commands cannot both succeed.
        with self._db.transaction():
            # Refuse when any account already exists.
            if self.has_accounts():
                # Explain that setup is finished.
                raise Conflict(ACCOUNTS_EXIST)
            # The first account is always an administrator, and nobody created it (the actor is None).
            return self.create(None, name=name, username=username, password=password, role="admin")

    # Creates one account after validating every field.
    def create(self, actor: dict | None, *, name: str, username: str, password: str, role: str,
               status: str = "Active", email: str | None = None) -> dict:
        # Validate and clean the inputs. Each helper raises ValidationError when a value is not acceptable.
        name, username = self._valid_name(name), self._valid_username(username)
        # Check the role is one of the allowed words.
        self._valid_role(role)
        # Check the status is Active or Disabled.
        self._valid_status(status)
        # Check the optional e-mail address.
        email = self._valid_email(email)
        # Check the password length.
        self._valid_password(password)
        # The duplicate check and the insert happen in one transaction.
        with self._db.transaction():
            # Usernames are unique regardless of capitals.
            if self._users.get_by_username(username):
                # Refuse the duplicate.
                raise Conflict("Username already exists. Choose a different username.")
            # A new unique id for the account.
            user_id = new_id()
            # Store the account; the password is saved only as a salted hash.
            self._users.insert({
                "id": user_id, "name": name, "username": username, "email": email, "role": role,
                "status": status, "password_hash": hash_password(password, self._s.pbkdf2_iterations),
                "created_at": now_iso(), "created_by": actor["id"] if actor else None,
            })
            # Write the audit entry: who created which account, with which role.
            self._audit.record("user.created", actor, "user", user_id, {"username": username, "role": role})
        # Return the stored account as read back from the database.
        return self._users.get(user_id)

    # Changes the name, e-mail, role or password of an account.
    def update(self, actor: dict, user_id: str, changes: dict) -> dict:
        """Edit name, e-mail, role or password. Status changes go through `set_status`."""
        # The validated changes that will be saved.
        fields: dict = {}
        # A record of what changed, for the audit trail.
        detail: dict = {}
        # Make every check and the update happen in one transaction.
        with self._db.transaction():
            # The account must exist (404 otherwise).
            target = self.get(user_id)
            # A new name was sent: validate it and keep it.
            if "name" in changes:
                # Validate the new name and keep it for saving.
                fields["name"] = self._valid_name(changes["name"])
            # A new e-mail was sent: validate it and keep it.
            if "email" in changes:
                # Validate the new e-mail and keep it for saving.
                fields["email"] = self._valid_email(changes["email"])
            # A new role was sent.
            if "role" in changes:
                # Check the role is allowed.
                self._valid_role(changes["role"])
                # Only a real change matters; an unchanged role is ignored.
                if changes["role"] != target["role"]:
                    # The last active administrator may not lose the role.
                    self._protect_last_admin(target, "change the role of")
                    # Keep the new role.
                    fields["role"] = changes["role"]
                    # Record the change for the audit trail.
                    detail["role"] = {"from": target["role"], "to": changes["role"]}
            # A new password, when given (an empty value is ignored).
            if changes.get("password"):
                # Check the password length.
                self._valid_password(changes["password"])
                # Keep only the salted hash of the new password.
                fields["password_hash"] = hash_password(changes["password"], self._s.pbkdf2_iterations)
                # The audit trail records that a password was reset, never the password itself.
                detail["password_reset"] = True
            # Nothing to change: refuse.
            if not fields:
                # Nothing was changed: refuse the empty request.
                raise ValidationError("No changes were provided.")
            # Save the changed fields and the time of the change.
            self._users.update_profile(user_id, fields, now_iso())
            # The audit detail is the role change or the password reset; otherwise just the names of the fields.
            self._audit.record("user.updated", actor, "user", user_id, detail or {"fields": sorted(fields)})
        # Return the updated account.
        return self._users.get(user_id)

    # Enables or disables an account.
    def set_status(self, actor: dict, user_id: str, status: str) -> dict:
        # Check the status text is allowed.
        self._valid_status(status)
        # The check and the change happen in one transaction.
        with self._db.transaction():
            # The account must exist.
            target = self.get(user_id)
            # Already in that state: nothing to do, return it unchanged.
            if target["status"] == status:
                # Already in the requested state: return the account unchanged.
                return target
            # Disabling is the only case that needs extra protection.
            if status == "Disabled":
                # Nobody may disable their own account; it would lock them out at once.
                if target["id"] == actor["id"]:
                    # Refuse the self-disable.
                    raise Conflict("You cannot disable your own account.")
                # The last active administrator must stay active.
                self._protect_last_admin(target, "disable")
            # Save the new status.
            self._users.update_profile(user_id, {"status": status}, now_iso())
            # Two different audit names: "user.disabled" or "user.enabled".
            self._audit.record("user.disabled" if status == "Disabled" else "user.enabled",
                               actor, "user", user_id, {"username": target["username"]})
        # Return the updated account.
        return self._users.get(user_id)

    # ------------------------------------------------------------------ rules
    # Refuses a change that would leave the platform without an active administrator.
    def _protect_last_admin(self, target: dict, verb: str) -> None:
        # Only relevant for an active administrator; if there are one or fewer, the change is refused.
        if target["role"] == "admin" and target["status"] == "Active" and self._users.count_active_admins() <= 1:
            # Explain which action was refused.
            raise Conflict(f"You cannot {verb} the last active administrator.")

    # Checks a full name: 2 to 80 characters after trimming the spaces.
    @staticmethod
    def _valid_name(value) -> str:
        # str(value or "") makes a missing value an empty text; strip() removes the spaces around it.
        value = str(value or "").strip()
        # The length must be between 2 and 80 characters.
        if not 2 <= len(value) <= 80:
            # Refuse a name of the wrong length.
            raise ValidationError("Full name must be between 2 and 80 characters.")
        # Return the cleaned name.
        return value

    # Checks a username against the allowed pattern.
    @staticmethod
    def _valid_username(value) -> str:
        # Clean the text the same way as the name.
        value = str(value or "").strip()
        # `.match` tests whether the whole text fits the pattern (the pattern itself has ^ and $).
        if not _USERNAME.match(value):
            # Refuse a username that breaks the rules.
            raise ValidationError("Username must be 3-32 characters: letters, digits, dot, dash or underscore.")
        # Return the cleaned username.
        return value

    # Checks that the role is one of the allowed words.
    @staticmethod
    def _valid_role(value) -> None:
        # Refuse any role that is not in the allowed list.
        if value not in ROLE_VALUES:
            # List the allowed roles in the message.
            raise ValidationError(f"Role must be one of: {', '.join(ROLE_VALUES)}.")

    # Checks that the status is Active or Disabled.
    @staticmethod
    def _valid_status(value) -> None:
        # Refuse any other text.
        if value not in ("Active", "Disabled"):
            # Explain the two allowed values.
            raise ValidationError("Status must be Active or Disabled.")

    # Checks the optional e-mail address. An empty or missing value means no address.
    @staticmethod
    def _valid_email(value) -> str | None:
        # No e-mail given at all: store nothing.
        if value is None:
            # No e-mail given: store nothing.
            return None
        # Only text is acceptable.
        if not isinstance(value, str):
            # Refuse anything that is not text.
            raise ValidationError("E-mail must be text.")
        # Remove the spaces around the address.
        value = value.strip()
        # A non-empty address must match the e-mail shape.
        if value and not _EMAIL.match(value):
            # Refuse a malformed address.
            raise ValidationError("E-mail address is not valid.")
        # `value or None` returns None for an empty text.
        return value or None

    # Checks the password length against the configured minimum.
    def _valid_password(self, value) -> None:
        # Refuse a value that is not text, or that is shorter than the minimum.
        if not isinstance(value, str) or len(value) < self._s.min_password_length:
            # Name the minimum length in the message.
            raise ValidationError(f"Password must be at least {self._s.min_password_length} characters.")
