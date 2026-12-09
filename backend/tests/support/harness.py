# FILE PURPOSE: builds test apps on temporary databases, prepares sample data, and provides the Api test client.
# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `io` provides an in-memory file, used to build multipart uploads.
import io
# `tempfile` creates temporary folders for test databases and sample files.
import tempfile
# `Path` is the file-path type.
from pathlib import Path

# pandas reads and writes the NASA CSV and builds test tables.
import pandas as pd

# The application factory, used to build every test app.
from app import create_app
# The real AI runner, used when a test does not supply a fake.
from app.ai.model_runner import XGBoostIsolationRunner
# The current time as text.
from app.clock import now_iso
# The project folder path and the Settings class.
from app.config import BACKEND_ROOT, Settings
# The engine type text, the operating-condition numbers, and the measurement column names.
from app.domain.engines import ENGINE_TYPE, OPERATING_CONDITIONS
# The engine id is built from its subset and unit; the measurement names list the sensor columns.
from app.domain.sensors import FILE_NAME_BY_KEY, MEASUREMENT_KEYS
# The CSV checker used to validate the sample file.
from app.ingestion import parse_sensor_csv
# The sign-in cookie's name and path, and the header the web app sends with every request.
from app.security.session_cookie import APP_HEADER, APP_HEADER_VALUE, COOKIE_NAME, COOKIE_PATH
# The engine repository, used to store sample engines directly.
from app.repositories.engines import EngineRepository
# A task runner that runs background jobs immediately, so tests can check results straight after a call.
from app.services.processing import InlineTaskRunner

# The administrator's name and password used by tests.
ADMIN = ("admin", "Admin-Password-1")
# The demonstration file: NASA's C-MAPSS test engines (707; the models were trained on NASA's separate training engines)
# with AeroGuard's column names. Each engine's record stops some cycles before failure; the RUL and RUL_CAPPED columns
# hold NASA's true remaining life, which uploads ignore and the parity test measures the accuracy against.
NASA_CSV = BACKEND_ROOT / "data" / "engine_sensor_history.csv"
# Remembers the sample file once it has been built, so it is built only once per test run.
_SLICE_CACHE: Path | None = None


# Builds a small CSV with the first few engines of each subset, cut from the NASA file.
def sensor_slice(engines_per_subset: int = 8) -> Path:
    """A small CSV (first N engines of each dataset) cut from the NASA demonstration file."""
    # `global` lets this function change the module-level cache variable.
    global _SLICE_CACHE
    # Reuse the file from an earlier call when it still exists.
    if _SLICE_CACHE and _SLICE_CACHE.exists():
        # Return the cached file.
        return _SLICE_CACHE
    # Read the whole NASA file into a table.
    frame = pd.read_csv(NASA_CSV)
    # For each subset, pick the first N unit numbers; explode turns each list into one row per unit.
    chosen = (frame.groupby("subset")["unit"].apply(lambda u: sorted(u.unique())[:engines_per_subset])
              .explode().reset_index())
    # Keep only the rows of the chosen engines (a join on subset and unit).
    keep = frame.merge(chosen, on=["subset", "unit"])
    # Write the smaller table to a new temporary file.
    path = Path(tempfile.mkdtemp()) / "slice.csv"
    # Write the smaller table to the file, without the row index.
    keep.to_csv(path, index=False)
    # Remember the file for later calls.
    _SLICE_CACHE = path
    # Return the new file's path.
    return path


# Builds the settings used by tests: a fixed secret, a temporary database, and cheap password hashing.
def make_settings(**overrides) -> Settings:
    # Create the settings object with the test values, plus any overrides.
    return Settings(secret_key="test-secret-key-test-secret-key-0000",
                    # A new temporary database file for every test.
                    database_path=Path(tempfile.mkdtemp()) / 'test.db', testing=True,
                    # A small number of password-hash rounds keeps the tests fast.
                    pbkdf2_iterations=1000, **overrides)


# Builds a complete app for a test, with the chosen fakes. Background work runs inline.
def make_app(*, runner=None, language_model=None, tasks=None, settings: Settings | None = None, **overrides):
    """A new, empty installation. Background work runs inline unless another task runner is given."""
    # Use the given settings, or build test settings with any overrides.
    settings = settings or make_settings(**overrides)
    # Use the given runner, or the real one.
    runner = runner or XGBoostIsolationRunner(settings.rul_model_path, settings.anomaly_model_path)
    # `tasks or InlineTaskRunner()` runs background work immediately, unless another runner is given.
    return create_app(settings, runner=runner, language_model=language_model, tasks=tasks or InlineTaskRunner())


# Creates the first administrator in a new app.
def create_admin(app) -> dict:
    # Create the administrator through the users service, with the test credentials.
    return app.extensions["aeroguard"].users.create_initial_admin(name="System Administrator", username=ADMIN[0],
                                                                  password=ADMIN[1])


# Stores a CSV's engines and readings directly, bypassing the upload workflow (as old data before batches).
def seed_engines(app, csv_path: Path) -> None:
    """Store engines and readings directly, as data recorded before batch tracking existed (no batch, no analysis)."""
    # Read the file's bytes, and validate them with the real CSV checker.
    content = Path(csv_path).read_bytes()
    # Validate the sample file with the real checker, as an upload would be.
    table = parse_sensor_csv(Path(csv_path).name, content, max_bytes=len(content))
    # The database of the test app.
    db = app.extensions["aeroguard"].db
    # A repository for engines, on that database.
    engines = EngineRepository(db)
    # One row per distinct engine id in the file.
    identities = table.frame.drop_duplicates("engine_id")
    # Store the engines and their readings together.
    with db.transaction():
        # Register every engine, with its type and operating-condition count.
        engines.add_engines([(r.engine_id, r.subset, int(r.unit), ENGINE_TYPE, OPERATING_CONDITIONS[r.subset], now_iso())
                             for r in identities.itertuples(index=False)])
        # batch_id=None: this data has no batch, as if it was recorded before batch tracking existed.
        engines.insert_readings(table.frame, batch_id=None)


# Builds a table of simple observations: every measurement equals 1 + cycle/1000.
def observations(engines: dict[str, range]) -> pd.DataFrame:
    """Sensor-data rows for {"FD001_901": range(1, 8), ...}; every measurement is 1 + cycle / 1000."""
    # The list of rows, collected before the table is built.
    rows = []
    # For each engine id and its range of cycles...
    for engine, cycles in engines.items():
        # Split the id "FD001_901" into the subset and the unit number.
        subset, unit = engine.split("_")
        # Build one row for every cycle of this engine.
        for cycle in cycles:
            # One row: identity, cycle, and every measurement set to the same value.
            # `**{...}` adds the measurement columns to the dictionary.
            rows.append({"subset": subset, "unit": int(unit), "cycle": cycle,
                         **{k: 1.0 + cycle / 1000 for k in MEASUREMENT_KEYS}})
    # Turn the rows into a table.
    return pd.DataFrame(rows)


# Turns a table into CSV bytes, as an upload would send them.
def csv_bytes(frame: pd.DataFrame) -> bytes:
    # to_csv without an index column, then encoded as UTF-8 bytes.
    return frame.rename(columns=FILE_NAME_BY_KEY).to_csv(index=False).encode("utf-8")


# A small test client that behaves like the web app: it keeps the sign-in cookie between requests, as a browser does,
# and every request carries the app's header.
class Api:
    """Tiny client that keeps the sign-in cookie and sends the app's header."""

    # Creates the client for an app; the fake address is used for the lockout counter.
    def __init__(self, app, client_address: str = "127.0.0.1"):
        # Flask's built-in test client sends requests without a real network, and keeps cookies like a browser.
        self.client = app.test_client()
        # Pretend every request comes from this address.
        self.client.environ_base["REMOTE_ADDR"] = client_address

    # The token in the sign-in cookie, or None when not signed in. Tests use it to keep a copy of a token.
    @property
    def token(self) -> str | None:
        # get_cookie finds the cookie the server set for the /api path.
        cookie = self.client.get_cookie(COOKIE_NAME, path=COOKIE_PATH)
        # Its value, or None without a cookie.
        return cookie.value if cookie else None

    # Puts a token into the sign-in cookie, as if the browser held it (tests of forged, expired and revoked tokens).
    def use_token(self, token: str) -> None:
        # Set the cookie the way the server does: same name and path, so it replaces the server's cookie.
        self.client.set_cookie(COOKIE_NAME, token, path=COOKIE_PATH)

    # Signs in; a successful answer sets the sign-in cookie, which the test client keeps.
    def login(self, username: str, password: str):
        # Send the sign-in request and return the answer, so the caller can check it.
        return self.post("/api/auth/login", {"username": username, "password": password})

    # Sends any request with the app's header, as the web app does; the test client adds the cookie by itself.
    def call(self, method: str, url: str, **kwargs):
        # Send the request with the app's header.
        return self.client.open(url, method=method, headers={APP_HEADER: APP_HEADER_VALUE}, **kwargs)

    # Short forms for the three common methods. `json=` sends a JSON body.
    def get(self, url, **kw): return self.call("GET", url, **kw)
    # Send a POST request, with an optional JSON body.
    def post(self, url, json=None, **kw): return self.call("POST", url, json=json, **kw)
    # Send a PATCH request, with an optional JSON body.
    def patch(self, url, json=None, **kw): return self.call("PATCH", url, json=json, **kw)

    # Uploads a CSV as the form field "file", the way a browser does.
    def upload(self, content: bytes, filename: str = "batch.csv"):
        # A multipart form request with the file in the "file" field.
        return self.call("POST", "/api/batches", data={"file": (io.BytesIO(content), filename)},
                         content_type="multipart/form-data")
