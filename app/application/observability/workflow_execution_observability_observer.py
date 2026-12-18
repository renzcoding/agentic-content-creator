"""Emit privacy-conscious operational workflow lifecycle events."""

from datetime import datetime, timezone
from time import monotonic
from collections.abc import Callable

from app.application.ports.workflow_observability_logger import (
    WorkflowObservabilityLogger,
)


class WorkflowExecutionObservabilityObserver:
    """Observe one workflow invocation using isolated monotonic timing state."""

    def __init__(
        self,
        logger: WorkflowObservabilityLogger,
        monotonic_clock: Callable[[], float] = monotonic,
        utc_clock: Callable[[], datetime] | None = None,
    ) -> None:
        if not isinstance(logger, WorkflowObservabilityLogger):
            raise TypeError(
                "Logger must implement WorkflowObservabilityLogger."
            )
        if not callable(monotonic_clock):
            raise TypeError("Monotonic clock must be callable.")
        if utc_clock is not None and not callable(utc_clock):
            raise TypeError("UTC clock must be callable or None.")

        self._logger = logger
        self._monotonic_clock = monotonic_clock
        self._utc_clock = utc_clock or (lambda: datetime.now(timezone.utc))
        self._workflow_started: float | None = None
        self._stage_started: dict[int, float] = {}

    def _emit(self, event: str, **fields: object) -> None:
        self._logger.log_event(
            event,
            {
                "component": "workflow",
                "timestamp": self._utc_clock(),
                **fields,
            },
        )

    def _duration(self, started_at: float | None) -> float | None:
        if started_at is None:
            return None
        return round(max(0.0, self._monotonic_clock() - started_at) * 1000, 3)

    def on_workflow_created(self, workflow_id, created_at) -> None:
        self._emit(
            "workflow.created",
            workflow_id=workflow_id,
            status="pending",
        )

    def on_workflow_started(self, workflow_id, started_at) -> None:
        self._workflow_started = self._monotonic_clock()
        self._emit(
            "workflow.started",
            workflow_id=workflow_id,
            status="in_progress",
        )

    def on_stage_started(self, stage_name, stage_order, started_at) -> None:
        self._stage_started[stage_order] = self._monotonic_clock()
        self._emit(
            "workflow.stage.started",
            stage_name=stage_name,
            stage_order=stage_order,
            status="in_progress",
        )

    def on_stage_completed(
        self,
        stage_name,
        stage_order,
        finished_at,
    ) -> None:
        started = self._stage_started.pop(stage_order, None)
        fields = {
            "stage_name": stage_name,
            "stage_order": stage_order,
            "status": "completed",
        }
        duration = self._duration(started)
        if duration is not None:
            fields["duration_ms"] = duration
        self._emit("workflow.stage.completed", **fields)

    def on_stage_failed(
        self,
        stage_name,
        stage_order,
        finished_at,
        error,
    ) -> None:
        started = self._stage_started.pop(stage_order, None)
        fields = {
            "stage_name": stage_name,
            "stage_order": stage_order,
            "status": "failed",
            "error_type": type(error).__name__,
        }
        duration = self._duration(started)
        if duration is not None:
            fields["duration_ms"] = duration
        self._emit("workflow.stage.failed", **fields)

    def on_workflow_completed(self, workflow_id, finished_at) -> None:
        fields = {
            "workflow_id": workflow_id,
            "status": "completed",
        }
        duration = self._duration(self._workflow_started)
        if duration is not None:
            fields["duration_ms"] = duration
        self._workflow_started = None
        self._stage_started.clear()
        self._emit("workflow.completed", **fields)

    def on_workflow_failed(self, workflow_id, finished_at, error) -> None:
        fields = {
            "workflow_id": workflow_id,
            "status": "failed",
            "error_type": type(error).__name__,
        }
        duration = self._duration(self._workflow_started)
        if duration is not None:
            fields["duration_ms"] = duration
        self._workflow_started = None
        self._stage_started.clear()
        self._emit("workflow.failed", **fields)
