# All SQL for the users table (accounts). Services ask this class for users; it runs the SQL and returns plain dictionaries.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# The database object with its six operations (execute, query_all, query_one, transaction...).
from ..db.database import Database


# One object per application: holds the database object and runs user-related SQL.
class UserRepository:
    # Called once by container.py. Saves the database object for the methods below.
    def __init__(self, db: Database):
        # The leading underscore marks the attribute as internal to this class.
        self._db = db

    # Counts all users. Used to decide whether any account exists yet.
    def count(self) -> int:
        # query_one returns a dictionary such as {"n": 3}; ["n"] reads the number.
        return self._db.query_one("SELECT COUNT(*) AS n FROM users")["n"]

    # Reads one user by id. Returns the row as a dictionary, or None when there is no such user.
    def get(self, user_id: str) -> dict | None:
        # The ? is replaced by user_id safely; (user_id,) is a one-item tuple, the comma makes it a tuple.
        return self._db.query_one("SELECT * FROM users WHERE id = ?", (user_id,))

    # Reads one user by username, ignoring capitals.
    def get_by_username(self, username: str) -> dict | None:
        # Case-insensitive: "Admin" and "admin" are the same account.
        # LOWER() turns both sides to lower case before they are compared.
        return self._db.query_one("SELECT * FROM users WHERE LOWER(username) = LOWER(?)", (username,))

    # Lists all users, oldest first.
    def list_all(self) -> list[dict]:
        # Sort by creation time, then by username for equal times.
        return self._db.query_all("SELECT * FROM users ORDER BY created_at, username")

    # Lists the active users who have one of the given roles (the alert recipients).
    def list_active_by_roles(self, roles: list[str]) -> list[dict]:
        """Active users with any of the given roles (the recipients of an alert)."""
        # Nobody to look up: return an empty list at once.
        if not roles:
            # Nobody to look up: return an empty list.
            return []
        # One "?" per role, joined with commas, for example "?,?" for two roles.
        marks = ",".join("?" for _ in roles)  # one "?" per role, for example "?,?" becomes IN (?,?)
        # The f-string inserts the placeholder list into the SQL text; the values themselves are passed separately.
        return self._db.query_all(
            f"SELECT * FROM users WHERE status = 'Active' AND role IN ({marks}) ORDER BY username", roles
        )

    # Counts the active administrators, so the last one can be protected.
    def count_active_admins(self) -> int:
        """Used to refuse disabling or demoting the last active administrator."""
        # Count the rows that are both administrators and active.
        return self._db.query_one(
            "SELECT COUNT(*) AS n FROM users WHERE role = 'admin' AND status = 'Active'"
        )["n"]

    # Adds a new user row.
    def insert(self, row: dict) -> None:
        # Run the INSERT statement.
        self._db.execute(
            # Lists the columns to fill; the ? marks are the values, in the same order.
            # NULL is written directly for last_access_at, because a new account has never signed in.
            "INSERT INTO users (id, name, username, email, password_hash, role, status, last_access_at,"
            " created_at, updated_at, created_by) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?)",
            # The values, in the same order as the ? marks. created_at is used twice: for created_at and for updated_at.
            # row.get("email") returns None when the key is missing, so a missing e-mail is stored as NULL.
            (row["id"], row["name"], row["username"], row.get("email"), row["password_hash"], row["role"],
             row["status"], row["created_at"], row["created_at"], row.get("created_by")),
        )

    # Changes some fields of a user.
    def update_profile(self, user_id: str, fields: dict, updated_at: str) -> None:
        """Change only the given fields. Column names come from a fixed allow-list, never from user input."""
        # The only columns that may be changed. This list stops anyone from changing a different column.
        allowed = {"name", "email", "role", "password_hash", "status"}
        # Keep only the requested names that appear on the allow-list.
        sets = [k for k in fields if k in allowed]
        # Nothing allowed to change: do nothing.
        if not sets:
            # Nothing allowed to change: do nothing.
            return
        # Build "name = ?, role = ?" for the SQL. The column names come from the allow-list, so this is safe.
        assignments = ", ".join(f"{k} = ?" for k in sets)  # for example "name = ?, role = ?"
        # Run the UPDATE statement.
        self._db.execute(
            # Always update the updated_at column too.
            f"UPDATE users SET {assignments}, updated_at = ? WHERE id = ?",
            # The values for the ? marks: the chosen field values, then updated_at, then the user id.
            [fields[k] for k in sets] + [updated_at, user_id],
        )

    # Records the time of a successful sign-in.
    def record_login(self, user_id: str, at: str) -> None:
        # Store the sign-in time on the user row.
        self._db.execute("UPDATE users SET last_access_at = ? WHERE id = ?", (at, user_id))
