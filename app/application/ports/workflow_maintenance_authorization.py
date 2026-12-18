"""Define the authorization contract for exclusive workflow maintenance."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class WorkflowMaintenanceAuthorization(Protocol):
    """Authorize an operation while exclusive maintenance is active."""

    def assert_active(self) -> None:
        """Raise when this authorization no longer owns maintenance."""
        ...
