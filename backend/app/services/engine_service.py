# Read-only views of one engine for its page: details, sensor history for the charts, and the assessment history. Changes nothing.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# The list of sensor names, used to check the requested sensor.
from ..domain.sensors import SENSOR_KEYS
# Errors: 404 for a missing engine, 422 for a bad request value.
from ..errors import NotFound, ValidationError
# The repositories this service reads from.
from ..repositories.analyses import AnalysisRepository
# The batch repository: reads the newest data per engine.
from ..repositories.batches import BatchRepository
# The engine repository: reads engine rows and reading counts.
from ..repositories.engines import EngineRepository
# The maintenance repository: counts maintenance records.
from ..repositories.maintenance import MaintenanceRepository


# The read-only engine service.
class EngineService:
    # Receives the repositories it reads from.
    def __init__(self, engines: EngineRepository, analyses: AnalysisRepository, batches: BatchRepository,
                 maintenance: MaintenanceRepository):
        # Keep each repository for the methods below.
        self._engines, self._analyses, self._batches, self._maintenance = engines, analyses, batches, maintenance

    # Returns the engine row, or raises NotFound when it does not exist.
    def require(self, engine_id: str) -> dict:
        """The engine, or a 404 error if it does not exist."""
        # Look the engine up.
        engine = self._engines.get(engine_id)
        # Not found: refuse with 404.
        if engine is None:
            # The engine does not exist: refuse with 404.
            raise NotFound("Engine not found.")
        # Return the engine row.
        return engine

    # Collects everything shown at the top of the engine page, in one dictionary.
    def detail(self, engine_id: str) -> dict:
        """Everything the top of the engine page needs, in one call."""
        # Raises 404 when the engine is missing.
        engine = self.require(engine_id)
        # Build the dictionary the engine page reads.
        return {
            "engine": engine,
            # The newest assessment, or None.
            "analysis": self._analyses.latest_for_engine(engine_id),
            # The newest batch that brought this engine data.
            "latest_data": self.latest_data(engine_id),
            # The number of stored cycles; .get(..., 0) gives zero when the engine has none.
            "recorded_cycles": self._engines.reading_counts([engine_id]).get(engine_id, 0),
            # How many assessments the engine has.
            "analysis_count": self._analyses.count_for_engine(engine_id),
            # How many maintenance records the engine has.
            "maintenance_count": self._maintenance.count_for_engine(engine_id),
        }

    # The newest batch that supplied data to this engine, or None.
    def latest_data(self, engine_id: str) -> dict | None:
        """The most recently received batch that added observations for the engine (None for older data)."""
        # Look up the engine's entry in the dictionary of newest data; None when it has none.
        return self._batches.latest_data_by_engine([engine_id]).get(engine_id)

    # One sensor's readings for the chart, after checking the request.
    def telemetry(self, engine_id: str, sensor: str, limit: int | None) -> list[dict]:
        """One sensor's readings over the engine's cycles (for the chart)."""
        # The engine must exist.
        self.require(engine_id)
        # Only the 21 known sensor names are accepted.
        if sensor not in SENSOR_KEYS:
            # Refuse any other name.
            raise ValidationError(f"Unknown sensor '{sensor}'.")
        # The limit, when given, must be between 1 and 5000 points.
        if limit is not None and not 1 <= limit <= 5000:
            # Refuse a limit outside the range.
            raise ValidationError("limit must be between 1 and 5000.")
        # Read the points from the repository.
        return self._engines.telemetry(engine_id, sensor, limit)

    # The assessment history of an engine, newest first.
    def history(self, engine_id: str) -> list[dict]:
        """All past assessments of the engine, newest first."""
        # The engine must exist.
        self.require(engine_id)
        # Return the assessments, newest first.
        return self._analyses.history_for_engine(engine_id)
