"""Represent exclusive ownership of workflow maintenance access."""

from threading import Lock
from types import TracebackType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.application.workflow_maintenance_coordinator import (
        WorkflowMaintenanceCoordinator,
    )


class WorkflowMaintenanceLease:
    """Hold exclusive maintenance access until explicitly released."""

    def __init__(
        self,
        coordinator: "WorkflowMaintenanceCoordinator",
        token: object,
    ) -> None:
        self._coordinator = coordinator
        self._token = token
        self._lock = Lock()
        self._released = False

    @property
    def released(self) -> bool:
        """Return whether this lease has been released."""
        with self._lock:
            return self._released

    def assert_active(self) -> None:
        """Verify that this lease still owns exclusive maintenance."""
        with self._lock:
            if self._released:
                raise RuntimeError("Maintenance authorization has been released.")

            self._coordinator._assert_maintenance_active(self._token)

    def release(self) -> None:
        """Release maintenance ownership exactly once."""
        with self._lock:
            if self._released:
                return

            self._coordinator._release_maintenance(self._token)
            self._released = True

    def __enter__(self) -> "WorkflowMaintenanceLease":
        """Return this lease as a context manager."""
        if self.released:
            raise RuntimeError("A released maintenance lease cannot be reused.")
        return self

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Release maintenance ownership when leaving the context."""
        self.release()
