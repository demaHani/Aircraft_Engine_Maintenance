# Runs long jobs in the background (sensor-data batches and fleet runs), and makes sure only one such job runs at a time.
# Progress is saved in the database after every engine, so a page refresh or another browser shows the true state.

# Lets type hints use modern syntax on any Python 3 version.
from __future__ import annotations

# `logging` records crashed background tasks.
import logging
# `threading` starts the background threads.
import threading
# `Callable` is the type hint for a function value; `Protocol` describes the runner contract.
from typing import Callable, Protocol

# The error raised when a second bulk job is refused.
from ..errors import Conflict
# The repositories that show whether a batch or a fleet run is still active.
from ..repositories.analyses import AnalysisJobRepository
# The batch repository: reads batches to see whether one is running.
from ..repositories.batches import BatchRepository

# A logger for this module.
log = logging.getLogger(__name__)


# The contract: any object with a submit(name, task) method can run background tasks.
class TaskRunner(Protocol):
    # `...` means no body here: only the method signature is declared.
    def submit(self, name: str, task: Callable[[], None]) -> None: ...


# The production runner: each task gets its own background thread.
class ThreadTaskRunner:
    """Runs each task in its own daemon thread."""

    # Starts `task` in a new thread and returns at once.
    def submit(self, name: str, task: Callable[[], None]) -> None:
        # Wraps the task so an unexpected error is logged instead of disappearing silently.
        def guarded() -> None:
            # Try to run the real task.
            try:
                # Run the job.
                task()
            # Tasks record their own failures; this handler only keeps the log complete.
            except Exception:  # tasks record their own failures; this only keeps the log complete
                # Write the error and traceback to the log.
                log.exception("Background task %s crashed", name)

        # Create and start a thread that runs `guarded`. daemon=True lets the server stop without waiting for it.
        threading.Thread(target=guarded, name=name, daemon=True).start()


# The test runner: runs each task right away, in the same thread, so the test can check the result at once.
class InlineTaskRunner:
    """Runs tasks immediately in the caller's thread (tests)."""

    # Simply calls the task.
    def submit(self, name: str, task: Callable[[], None]) -> None:
        # Run the job now, in this thread.
        task()


# Allows only one bulk job at a time. It is checked inside the transaction that starts a job.
class ProcessingGate:
    """Allows one bulk analysis at a time. Call `ensure_idle` inside the write transaction that starts the work,
    so two simultaneous requests cannot both pass the check."""

    # Receives the repositories that show whether something is running.
    def __init__(self, batches: BatchRepository, jobs: AnalysisJobRepository):
        # Keep both repositories for the check.
        self._batches, self._jobs = batches, jobs

    # Raises Conflict (409) if a batch or a fleet run is still going.
    def ensure_idle(self) -> None:
        """Raise 409 Conflict when a batch or fleet run is still in progress."""
        # Find every batch that is still being processed.
        active = self._batches.active()
        # When there is one, refuse and name it.
        if active:
            # A batch is still running: refuse the new job and name the batch.
            raise Conflict(f"Batch {active[0]['id']} is still being processed. Try again when it has finished.")
        # When a fleet run is going, refuse as well.
        if self._jobs.running():
            # A fleet run is still running: refuse the new job.
            raise Conflict("A fleet analysis is running. Try again when it has finished.")
