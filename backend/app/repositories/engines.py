# SQL for engines and their raw sensor readings: reading, storing, and preparing the data for the AI models.
# Readings are stored exactly as uploaded, never preprocessed; the AI always recomputes its features from them.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# numpy: fast number arrays, and the sign-bit test that tells -0.0 from 0.0.
import numpy as np
# pandas: the table type used to hand data to the AI.
import pandas as pd

# The database object.
from ..db.database import Database
# The names of the measurement columns, the full column list of one observation, and the sensor keys.
from ..domain.sensors import MEASUREMENT_KEYS, SENSOR_DATA_COLUMNS, SENSOR_KEYS

# The position of setting_2, the flight Mach number, inside the list of measurements (used to find it in a numpy array).
# Some sea-level rows record a Mach number of exactly -0.0. Databases may drop the sign of a zero, but the AI team's RUL
# preprocessing writes the rounded Mach number as text, and "-0.0" and "0.0" are two different flight-condition keys in
# its trained normaliser (FD001|0_-0.0 and FD001|0_0.0). So the sign is kept in its own column and restored when read.
_SETTING_2 = MEASUREMENT_KEYS.index("setting_2")
# Builds "r.setting_1, r.setting_2, ..." for use in SELECT statements (r is the alias of the readings table).
_MEASUREMENT_SQL = ", ".join(f"r.{c}" for c in MEASUREMENT_KEYS)
# Every engine row plus its highest recorded cycle, named current_cycle. The sub-query runs once per engine.
_ENGINE_SELECT = ("SELECT e.*, (SELECT MAX(cycle) FROM sensor_readings s WHERE s.engine_id = e.id) AS current_cycle"
                  " FROM engines e")


# Builds "?,?,?" for a list of values, one ? per value.
def _marks(values) -> str:
    # One "?" for each value, joined with commas.
    return ",".join("?" for _ in values)


# Repository for engines and their sensor readings.
class EngineRepository:
    """Engines and their raw sensor observations (never preprocessed values)."""

    # Runs when the repository is created; keeps the database object.
    def __init__(self, db: Database):
        # Store the database object for the methods below.
        self._db = db

    # ---- engines
    # Counts all engines (dashboard total).
    def count(self) -> int:
        # Read the total from the single returned row.
        return self._db.query_one("SELECT COUNT(*) AS n FROM engines")["n"]

    # Reads one engine with its current cycle.
    def get(self, engine_id: str) -> dict | None:
        # Appends the WHERE clause to the shared SELECT; (engine_id,) passes the id safely.
        return self._db.query_one(f"{_ENGINE_SELECT} WHERE e.id = ?", (engine_id,))

    # Reads several engines at once, returned as a dictionary keyed by id.
    def get_many(self, engine_ids: list[str]) -> dict[str, dict]:
        # Nothing requested: nothing returned.
        if not engine_ids:
            # No engines requested: nothing to return.
            return {}
        # Read every requested engine in one query.
        rows = self._db.query_all(f"{_ENGINE_SELECT} WHERE e.id IN ({_marks(engine_ids)})", engine_ids)
        # Turn the rows into a dictionary: engine id -> row.
        return {r["id"]: r for r in rows}

    # Lists every engine, in subset and unit order.
    def list_all(self) -> list[dict]:
        # Sort by subset name, then by engine number.
        return self._db.query_all(f"{_ENGINE_SELECT} ORDER BY e.subset, e.unit")

    # Lists only the engine ids, in order.
    def ids(self) -> list[str]:
        # Read the ids in subset and unit order, then keep only the id text.
        return [r["id"] for r in self._db.query_all("SELECT id FROM engines ORDER BY subset, unit")]

    # Returns the ids from the given list that already exist in the engines table.
    def existing_ids(self, engine_ids: list[str]) -> set[str]:
        # Nothing to check: return an empty set.
        if not engine_ids:
            # No engines requested: nothing to check.
            return set()
        # Read the ids that match the given list.
        rows = self._db.query_all(f"SELECT id FROM engines WHERE id IN ({_marks(engine_ids)})", engine_ids)
        # A set comprehension: the ids as a set (no duplicates, fast membership tests).
        return {r["id"] for r in rows}

    # Registers new engines in one go.
    def add_engines(self, rows: list[tuple]) -> None:
        """rows: (id, subset, unit, engine_type, operating_conditions, created_at) for engines not yet stored."""
        # Insert every engine tuple in one call.
        self._db.executemany(
            "INSERT INTO engines (id, subset, unit, engine_type, operating_conditions, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)", rows)

    # ---- observations
    # Stores all the new sensor readings of an upload.
    def insert_readings(self, readings: pd.DataFrame, batch_id: str | None) -> int:
        """Store raw observations (columns: engine_id, cycle and every measurement). Never overwrites: an
        (engine, cycle) that is already stored violates the primary key and aborts the caller's transaction."""
        # Take only the measurement columns and convert them to a numpy table of decimal numbers.
        values = readings[list(MEASUREMENT_KEYS)].to_numpy(dtype=float)
        # The setting_2 column of that table (all rows, one column).
        setting_2 = values[:, _SETTING_2]
        # Databases differ on whether -0.0 keeps its sign, and the RUL model's regime key depends on it.
        # A value is "negative zero" when it equals zero AND its sign bit is set. Converted to 1 and 0, then to a list.
        negative_zero = ((setting_2 == 0.0) & np.signbit(setting_2)).astype(int).tolist()
        # The column names of the INSERT, in order: identity, cycle, measurements, the sign flag and the batch.
        columns = ("engine_id", "cycle", *MEASUREMENT_KEYS, "setting_2_negative_zero", "batch_id")
        # One tuple per reading. zip(..., strict=True) walks the four lists together and fails if their lengths differ.
        rows = [(engine, int(cycle), *measured, flag, batch_id)
                for engine, cycle, measured, flag in zip(readings["engine_id"], readings["cycle"], values.tolist(),
                                                         negative_zero, strict=True)]
        # Insert all the rows; the ? marks are generated to match the number of columns.
        self._db.executemany(
            f"INSERT INTO sensor_readings ({', '.join(columns)}) VALUES ({_marks(columns)})", rows)
        # Return how many readings were stored.
        return len(rows)

    # Counts the stored readings of each given engine (used to check the minimum number of cycles).
    def reading_counts(self, engine_ids: list[str]) -> dict[str, int]:
        # Nothing requested: nothing returned.
        if not engine_ids:
            # No engines requested: nothing to count.
            return {}
        # Count readings per engine.
        rows = self._db.query_all(
            # GROUP BY engine_id gives one count per engine.
            f"SELECT engine_id, COUNT(*) AS n FROM sensor_readings WHERE engine_id IN ({_marks(engine_ids)})"
            " GROUP BY engine_id", engine_ids)
        # Turn the rows into a dictionary: engine id -> number of readings.
        return {r["engine_id"]: r["n"] for r in rows}

    # Counts every stored reading in the system (dashboard total).
    def readings_count(self) -> int:
        # Read the total from the single returned row.
        return self._db.query_one("SELECT COUNT(*) AS n FROM sensor_readings")["n"]

    # The stored readings of some engines, shaped like an upload, so the import can detect repeats and conflicts.
    def observations(self, engine_ids: list[str]) -> pd.DataFrame:
        """Stored observations of these engines (engine_id, cycle, measurements, batch_id), to compare an upload with."""
        # The f-string inserts the measurement columns and the list of ? marks; the ids are passed as values.
        return self._frame(
            f"SELECT r.engine_id AS engine_id, r.cycle AS cycle, {_MEASUREMENT_SQL}, r.setting_2_negative_zero,"
            f" r.batch_id AS batch_id FROM sensor_readings r WHERE r.engine_id IN ({_marks(engine_ids)})",
            engine_ids, ("engine_id", "cycle", *MEASUREMENT_KEYS, "batch_id"))

    # The complete history of the given engines, in exactly the column layout the AI preprocessing expects.
    def history_frame(self, engine_ids: list[str]) -> pd.DataFrame:
        """Full observation history in the column layout the AI preprocessing expects (empty frame if none)."""
        # JOIN gives each reading its engine's subset and unit; ORDER BY keeps each engine's history in cycle order.
        return self._frame(
            f"SELECT e.subset AS subset, e.unit AS unit, r.cycle AS cycle, {_MEASUREMENT_SQL}, r.setting_2_negative_zero"
            f" FROM sensor_readings r JOIN engines e ON e.id = r.engine_id WHERE r.engine_id IN ({_marks(engine_ids)})"
            " ORDER BY e.subset, e.unit, r.cycle", engine_ids, SENSOR_DATA_COLUMNS)

    # One sensor's values over the cycles of one engine, for the telemetry chart.
    def telemetry(self, engine_id: str, sensor_key: str, limit: int | None) -> list[dict]:
        """One sensor's values over cycles for the engine page chart (the newest `limit` cycles, oldest first)."""
        # The column name is inserted into the SQL text, so it is first checked against the fixed sensor list.
        if sensor_key not in SENSOR_KEYS:
            # Refuse any name that is not a known sensor.
            raise ValueError(f"Unknown sensor {sensor_key}")
        # The sensor name is now safe to put in the text; the engine id is still a ? value.
        sql = (f"SELECT cycle, {sensor_key} AS value, batch_id FROM sensor_readings WHERE engine_id = ?"
               " ORDER BY cycle DESC")
        # The values for the ? marks, starting with the engine id.
        params: list = [engine_id]
        # Optionally keep only the newest `limit` rows.
        if limit:
            # Add the LIMIT clause and its value.
            sql += " LIMIT ?"
            # Limit the number of rows to the requested amount.
            params.append(limit)
        # The query returned the newest first; reversed() puts the rows back in oldest-first order for the chart.
        return list(reversed(self._db.query_all(sql, params)))

    # ---- helpers
    # Runs a query and turns the result into a DataFrame, restoring the -0.0 signs.
    def _frame(self, sql: str, engine_ids: list[str], columns: tuple[str, ...]) -> pd.DataFrame:
        """Run the query and return a DataFrame with -0.0 restored in setting_2 and the columns in order."""
        # No ids means no query at all.
        rows = self._db.query_all(sql, engine_ids) if engine_ids else []
        # No rows: an empty table with the right column names.
        if not rows:
            # No rows came back: return an empty table with the right columns.
            return pd.DataFrame(columns=list(columns))
        # Build the table from the rows.
        frame = pd.DataFrame(rows)
        # Take the negative-zero flag out of the table (pop removes it) and read it as True and False.
        negative_zero = frame.pop("setting_2_negative_zero").to_numpy(dtype=bool)
        # Where the flag is set, put back -0.0; elsewhere keep the stored setting_2 value.
        frame["setting_2"] = np.where(negative_zero, -0.0, frame["setting_2"])
        # Return only the requested columns, in the requested order.
        return frame[list(columns)]
