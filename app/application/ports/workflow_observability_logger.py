"""Define the application boundary for operational observability events."""

from collections.abc import Mapping
from typing import Protocol, runtime_checkable


@runtime_checkable
class WorkflowObservabilityLogger(Protocol):
    """Accept structured operational events without owning their destination."""

    def log_event(
        self,
        event: str,
        fields: Mapping[str, object] | None = None,
    ) -> None:
        """Deliver one event with structured, already-sanitized fields."""
        ...
