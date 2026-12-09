# FILE PURPOSE: tests a brand-new installation: empty database, the admin command, serving the built website, and .env loading.
# os reads and changes environment variables and the working folder; subprocess runs manage.py;
# sys gives the Python executable; tempfile makes temporary folders; unittest is the test framework.
import os
# Run manage.py as a separate process.
import subprocess
# The Python program running these tests.
import sys
# Create temporary folders for the test database.
import tempfile
# The standard test framework.
import unittest
# Path works with file paths; mock temporarily replaces environment variables.
from pathlib import Path
# Replace an environment variable for one block of code.
from unittest import mock

# The project paths and the settings class; the errors the services raise; test helpers and the fake AI.
from app.config import BACKEND_ROOT, Settings
# The two errors the services raise.
from app.errors import Conflict, ValidationError
# The helpers for the admin, the client and the app.
from tests.support.harness import ADMIN, Api, create_admin, make_app
# The fake AI runner.
from tests.support.stubs import StubRunner

# A password that meets the policy, used by the tests below.
PASSWORD = "Passw0rd!x"


# Tests of a fresh app: it starts empty, and the first administrator can only be created once.
class FreshInstallTests(unittest.TestCase):
    # A fresh app with its own empty database.
    def setUp(self):
        # Build a brand-new app with an empty database.
        self.app = make_app(runner=StubRunner())
        # The service container, for reading the database.
        self.c = self.app.extensions["aeroguard"]

    # Close the database after each test.
    def tearDown(self):
        # Close the database after the test.
        self.c.db.close()

    # Counts the rows of one table.
    def count(self, table: str) -> int:
        # Count the rows of one table.
        return self.c.db.query_one(f"SELECT COUNT(*) AS n FROM {table}")["n"]

    # Every data table is empty; only the two default alert rules exist.
    def test_a_new_installation_has_no_fleet_data_only_required_configuration(self):
        # Every data table that must be empty on a new install.
        for table in ("users", "engines", "sensor_readings", "data_batches", "analyses", "alerts"):
            # Each table must hold zero rows.
            self.assertEqual(self.count(table), 0, table)
        # Only the two default alert rules exist.
        self.assertEqual(self.count("alert_rules"), 2)

    # Starting the app again does not import or analyse anything.
    def test_restarting_never_imports_or_analyses_anything(self):
        # Restart the app on the same database; nothing must be imported.
        make_app(runner=StubRunner(), settings=self.c.settings).extensions["aeroguard"].db.close()
        # Counts stay the same after the restart: 0 engines, 0 analyses, 2 rules.
        self.assertEqual((self.count("engines"), self.count("analyses"), self.count("alert_rules")), (0, 0, 2))

    # A too-short password is refused and nothing is created; after a valid creation, a second one is refused.
    def test_the_first_administrator_can_be_created_only_once(self):
        # A too-short password must be refused.
        with self.assertRaises(ValidationError):
            # The creation attempt uses a 5-character password.
            self.c.users.create_initial_admin(name="Admin", username="admin", password="short")
        # Nothing was created by the refused attempt.
        self.assertEqual(self.count("users"), 0)
        # Create the real admin with a valid password.
        create_admin(self.app)
        # A second creation must be refused.
        with self.assertRaises(Conflict):
            # Try to create another first administrator.
            self.c.users.create_initial_admin(name="Second", username="second", password=PASSWORD)
        # Still exactly one account.
        self.assertEqual(self.count("users"), 1)

    # The whole first-day path: set up the admin, create the other accounts, and see an empty dashboard.
    def test_from_setup_to_an_empty_dashboard(self):
        # Create the first administrator.
        create_admin(self.app)
        # A client that is not signed in yet.
        admin = Api(self.app)
        # The administrator signs in successfully.
        self.assertEqual(admin.login(*ADMIN).status_code, 200)
        # Create the supervisor and the engineer accounts.
        for username, role in (("sup1", "supervisor"), ("eng1", "engineer")):
            # Post a new user for this role through the API.
            resp = admin.post("/api/users", {"name": f"{username} Tester", "username": username, "password": PASSWORD,
                                             "role": role})
            # The account is created: 201.
            self.assertEqual(resp.status_code, 201)
        # Two clients, one per role.
        supervisor, engineer = Api(self.app), Api(self.app)
        # The supervisor signs in.
        supervisor.login("sup1", PASSWORD)
        # The engineer signs in.
        engineer.login("eng1", PASSWORD)
        # Read the fleet summary as the supervisor.
        summary = supervisor.get("/api/fleet/summary").get_json()
        # A new install has no engines, batches, imports, assessments or latest batch.
        self.assertEqual((summary["total"], summary["batches"]["total"], summary["batches"]["imported"],
                          summary["assessments"], summary["batches"]["latest"]), (0, 0, 0, 0, None))
        # No engines are visible to the engineer.
        self.assertEqual(engineer.get("/api/engines").get_json()["engines"], [])
        # A fleet run cannot start with no engines; the message tells the user what to do.
        resp = supervisor.post("/api/fleet/analysis")
        # Starting a fleet run with no engines is refused: 409.
        self.assertEqual(resp.status_code, 409)
        # The message tells the user to upload a batch first.
        self.assertIn("Upload a sensor-data batch first", resp.get_json()["error"]["message"])

    # The manage.py command creates the administrator, and a second run is refused.
    def test_create_admin_command(self):
        # A temporary database and a fixed secret key for the command.
        database = str(Path(tempfile.mkdtemp()) / 'cli.db')
        # A temporary database file for the command.
        env = {**os.environ, "SECRET_KEY": "cli-test-secret-key-cli-test-secret-key", "DATABASE_PATH": database,
               "PBKDF2_ITERATIONS": "1000"}

        # Runs manage.py with the password supplied on standard input.
        def run():
            # Run the manage.py create-admin command in a subprocess.
            return subprocess.run([sys.executable, "manage.py", "create-admin", "--username", "boss", "--name",
                                   "Boss Admin", "--password-stdin"], input="Str0ng-Passw0rd\n", text=True,
                                  capture_output=True, cwd=BACKEND_ROOT, env=env, timeout=120)

        # First run: the command should create the admin.
        first = run()
        # It exits with code 0; otherwise show its error text.
        self.assertEqual(first.returncode, 0, first.stderr)
        # The success message is printed.
        self.assertIn("Administrator 'boss' created", first.stdout)
        # Second run: the command must refuse, because an account exists.
        second = run()
        # The exit code is not zero.
        self.assertNotEqual(second.returncode, 0)
        # The refusal message is printed to the error output.
        self.assertIn("Accounts already exist", second.stderr)


# Tests that the built website is served by Flask when a folder is configured.
class BuiltFrontendTests(unittest.TestCase):
    # A relative FRONTEND_DIST is resolved from the current folder; the built files are then served.
    def test_a_relative_frontend_dist_is_served_from_the_directory_the_server_started_in(self):
        # A temporary folder for a fake frontend build.
        root = Path(tempfile.mkdtemp())
        # Create a small fake build: an index page and one script file.
        (root / "dist" / "assets").mkdir(parents=True)
        # A fake index page as the build output.
        (root / "dist" / "index.html").write_text("<!doctype html><title>AeroGuard</title>")
        # A fake script file inside assets.
        (root / "dist" / "assets" / "app.js").write_text("console.log('app')")
        # Remember the current folder to restore later.
        started_in = os.getcwd()
        # Start of the block that always restores the folder.
        try:
            # Pretend the server was started in the temporary folder, then read the setting.
            os.chdir(root)
            # Set FRONTEND_DIST to a relative folder name.
            with mock.patch.dict(os.environ, {"FRONTEND_DIST": "dist"}):
                # Read the setting with the folder as the start folder.
                dist = Settings.from_env(root / "no.env").frontend_dist
        # Always return to the original folder.
        finally:
            # Go back to the original folder, even if an error happened.
            os.chdir(started_in)
        # The resolved path points to the temporary build.
        self.assertEqual(dist, (root / "dist").resolve())

        # Build an app that serves that build folder.
        app = make_app(runner=StubRunner(), frontend_dist=dist)
        # A client for the new app.
        client = Api(app).client
        # Begin the block that serves the built website's pages.
        try:
            # A real file is served with status 200 and its content.
            script = client.get("/assets/app.js")
            # A real file is served with status 200 and its content.
            self.assertEqual((script.status_code, script.get_data(as_text=True)), (200, "console.log('app')"))
            # A page address that the React app handles itself falls back to index.html.
            page = client.get("/engines/FD001_1")  # a client-side route falls back to the app's page
            # An unknown page path falls back to index.html.
            self.assertIn("<title>AeroGuard</title>", page.get_data(as_text=True))
            # The page carries the content security policy for web pages.
            self.assertIn("script-src 'self'", page.headers["Content-Security-Policy"])
            # An unknown API address is a JSON 404, not the web page.
            self.assertEqual(client.get("/api/unknown").status_code, 404)
            # Close both answers.
            script.close(), page.close()
        # Always clean up the app's database, even when a test fails.
        finally:
            # Close the database.
            app.extensions["aeroguard"].db.close()


# Tests of reading the .env file: its values are used, but real environment variables win.
class EnvironmentFileTests(unittest.TestCase):
    # The value in the environment (30 minutes) wins over the .env file (60); other values come from the file.
    def test_the_root_env_file_is_read_but_real_environment_variables_win(self):
        # A temporary folder with a .env file.
        env_file = Path(tempfile.mkdtemp()) / ".env"
        # Write the .env file with three values.
        env_file.write_text("SECRET_KEY=from-the-env-file-0123456789abcdef\nMAX_UPLOAD_MB=7\nTOKEN_TTL_MINUTES=60\n")
        # Set TOKEN_TTL_MINUTES in the environment; it must win over the file.
        with mock.patch.dict(os.environ, {"TOKEN_TTL_MINUTES": "30"}, clear=False):
            # Remove the two variables that are only in the file, so the file's values are used.
            for key in ("SECRET_KEY", "MAX_UPLOAD_MB"):
                # Remove the two values that only the file sets.
                os.environ.pop(key, None)
            # Read the settings from the file.
            settings = Settings.from_env(env_file)
        # The file's values are used, except the environment's TTL of 30.
        self.assertEqual((settings.secret_key, settings.max_upload_mb, settings.token_ttl_minutes),
                         ("from-the-env-file-0123456789abcdef", 7, 30))
