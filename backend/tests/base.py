# FILE PURPOSE: the shared starting point for API tests. Every API test class inherits from AppTestCase.
# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `unittest` provides the TestCase base class that the test runner understands.
import unittest

# The helpers that build apps, sign in clients and load the sample engines.
from tests.support.harness import ADMIN, Api, create_admin, make_app, seed_engines, sensor_slice

# The password given to the engineer and supervisor accounts created by the tests.
PASSWORD = "Passw0rd!x"


# The base class. Each test class that inherits it gets a fresh app for every test method.
class AppTestCase(unittest.TestCase):
    """Fresh app per test with one admin, engineer and supervisor. Unless `seed` is False, the 32-engine NASA slice
    is stored as data recorded before batch tracking (no batch record, no analysis)."""
    # Class-level defaults that subclasses may override.
    runner = None             # not used by the base class (kept for subclasses)
    # None means no Groq model in tests, unless a subclass sets one.
    language_model = None     # None = no Groq model in tests unless a subclass sets one
    # True means the 32 NASA engines are loaded before each test.
    seed = True               # True = load the 32 NASA engines before each test
    # Extra settings for the app, for example {"smtp_host": ...}; an empty dictionary by default.
    app_overrides: dict = {}  # extra settings, e.g. {"smtp_host": ...}

    # Runs before every test method: builds a fresh app and signs in three users.
    def setUp(self):
        # Build the app with the runner from make_runner and any overrides.
        self.app = make_app(runner=self.make_runner(), language_model=self.language_model, **self.app_overrides)
        # The service container, used by tests that look inside the system.
        self.c = self.app.extensions["aeroguard"]
        # Create the first administrator directly through the service.
        create_admin(self.app)
        # Optionally load the sample engines straight into the database.
        if self.seed:
            # Store the 32 sample engines and their readings.
            seed_engines(self.app, sensor_slice())
        # Sign in as the administrator.
        self.admin = self.api_for(*ADMIN)
        # Create and sign in an engineer and a supervisor through the API, as a real administrator would.
        self.engineer = self.make_user("eng1", "engineer")
        # The supervisor account, created the same way.
        self.supervisor = self.make_user("sup1", "supervisor")

    # Runs after every test method: closes the database connection.
    def tearDown(self):
        # Close the database so the temporary file can be removed.
        self.c.db.close()

    # Subclasses return the runner they want (for example StubRunner); None means the real one is built.
    def make_runner(self):
        # By default, no fake runner is given.
        return None

    # Creates a test client and signs it in as the given user; the assert stops the test if the sign-in fails.
    def api_for(self, username: str, password: str) -> Api:
        # A new client for this app.
        api = Api(self.app)
        # The sign-in must succeed; otherwise the test stops here.
        assert api.login(username, password).status_code == 200
        # Return the signed-in client.
        return api

    # Creates an account through the administrator's API and returns a client signed in as that account.
    def make_user(self, username: str, role: str, status: str = "Active") -> Api:
        # Ask the administrator's client to create the account.
        resp = self.admin.post("/api/users", {"name": f"{username} Tester", "username": username,
                                              "password": PASSWORD, "role": role, "status": status,
                                              "email": f"{username}@example.com"})
        # The account must be created (201); otherwise the test stops and shows the error.
        assert resp.status_code == 201, resp.get_json()
        # A disabled account cannot sign in, so its client is returned without signing in.
        return self.api_for(username, PASSWORD) if status == "Active" else Api(self.app)

    # Reads a user's id straight from the database, because tests need ids for their URLs.
    def user_id(self, username: str) -> str:
        # Select the id of the user with this username.
        return self.c.db.query_one("SELECT id FROM users WHERE username = ?", (username,))["id"]

    # The engine alerts in a user's inbox, leaving out summary and system notices.
    def engine_alerts(self, api: Api) -> list[dict]:
        """The engine alerts in a user's inbox (summary and system notifications excluded)."""
        # Keep only the notifications whose kind is "engine".
        return [n for n in api.get("/api/notifications").get_json()["notifications"] if n["kind"] == "engine"]
