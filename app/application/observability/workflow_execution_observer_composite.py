"""Compose fail-closed persistence and failure-isolated telemetry observers."""

from app.application.ports.workflow_observability_logger import (
    WorkflowObservabilityLogger,
)
from app.workflows.workflow_execution_observer import (
    WorkflowExecutionObserver,
)


class WorkflowExecutionObserverComposite:
    """Invoke persistence first, then isolate operational telemetry failures."""

    def __init__(
        self,
        persistence_observer: WorkflowExecutionObserver,
        telemetry_observer: WorkflowExecutionObserver,
        logger: WorkflowObservabilityLogger,
    ) -> None:
        if not isinstance(persistence_observer, WorkflowExecutionObserver):
            raise TypeError("Persistence observer is invalid.")
        if not isinstance(telemetry_observer, WorkflowExecutionObserver):
            raise TypeError("Telemetry observer is invalid.")
        if not isinstance(logger, WorkflowObservabilityLogger):
            raise TypeError("Logger must implement WorkflowObservabilityLogger.")

        self._persistence_observer = persistence_observer
        self._telemetry_observer = telemetry_observer
        self._logger = logger

    def _dispatch(self, callback: str, *args: object) -> None:
        getattr(self._persistence_observer, callback)(*args)

        try:
            getattr(self._telemetry_observer, callback)(*args)
        except Exception as exc:
            try:
                self._logger.log_event(
                    "observability.telemetry_failed",
                    {
                        "component": "workflow",
                        "callback": callback,
                        "error_type": type(exc).__name__,
                    },
                )
            except Exception:
                pass

    def on_workflow_created(self, workflow_id, created_at) -> None:
        self._dispatch("on_workflow_created", workflow_id, created_at)

    def on_workflow_started(self, workflow_id, started_at) -> None:
        self._dispatch("on_workflow_started", workflow_id, started_at)

    def on_stage_started(self, stage_name, stage_order, started_at) -> None:
        self._dispatch(
            "on_stage_started",
            stage_name,
            stage_order,
            started_at,
        )

    def on_stage_completed(self, stage_name, stage_order, finished_at) -> None:
        self._dispatch(
            "on_stage_completed",
            stage_name,
            stage_order,
            finished_at,
        )

    def on_stage_failed(
        self,
        stage_name,
        stage_order,
        finished_at,
        error,
    ) -> None:
        self._dispatch(
            "on_stage_failed",
            stage_name,
            stage_order,
            finished_at,
            error,
        )

    def on_workflow_completed(self, workflow_id, finished_at) -> None:
        self._dispatch(
            "on_workflow_completed",
            workflow_id,
            finished_at,
        )

    def on_workflow_failed(self, workflow_id, finished_at, error) -> None:
        self._dispatch(
            "on_workflow_failed",
            workflow_id,
            finished_at,
            error,
        )
