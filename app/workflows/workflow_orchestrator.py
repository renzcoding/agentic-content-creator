"""Orchestrate sequential workflow stage execution."""

from collections.abc import Iterable
from datetime import datetime, timezone

from app.workflows.workflow_context import WorkflowContext
from app.workflows.workflow_execution_observer import (
    WorkflowExecutionObserver,
)
from app.workflows.workflow_lifecycle_manager_factory import (
    WorkflowLifecycleManagerFactory,
)
from app.workflows.workflow_result import WorkflowResult
from app.workflows.workflow_stage_handler import WorkflowStageHandler
from app.workflows.workflow_stage_outcome import WorkflowStageOutcome
from app.workflows.workflow_stage_result import WorkflowStageResult
from app.workflows.workflow_stage_status import WorkflowStageStatus
from app.workflows.workflow_status import WorkflowStatus


class WorkflowOrchestrator:
    """Execute workflow stage handlers in their registered order."""

    def __init__(
        self,
        stage_handlers: Iterable[WorkflowStageHandler],
        lifecycle_manager_factory: WorkflowLifecycleManagerFactory | None = None,
    ) -> None:
        """Initialize the orchestrator with ordered handlers and optional lifecycle management."""
        if lifecycle_manager_factory is not None and not isinstance(
            lifecycle_manager_factory,
            WorkflowLifecycleManagerFactory,
        ):
            raise TypeError(
                "Lifecycle manager factory must be a "
                "WorkflowLifecycleManagerFactory."
            )

        if isinstance(stage_handlers, (str, bytes)):
            raise TypeError("Stage handlers must be an iterable of handlers.")

        try:
            handlers = tuple(stage_handlers)
        except TypeError:
            raise TypeError(
                "Stage handlers must be an iterable of handlers."
            ) from None

        if not handlers:
            raise ValueError("At least one stage handler is required.")

        stage_names: set[str] = set()
        validated_handlers = []

        for handler in handlers:
            if not isinstance(handler, WorkflowStageHandler):
                raise TypeError(
                    "Every stage handler must implement WorkflowStageHandler."
                )

            stage_name = handler.stage_name

            if not isinstance(stage_name, str):
                raise TypeError("Stage handler name must be a string.")

            normalized_name = stage_name.strip()

            if not normalized_name:
                raise ValueError("Stage handler name must not be empty.")

            if normalized_name in stage_names:
                raise ValueError(
                    f"Duplicate workflow stage name: '{normalized_name}'."
                )

            stage_names.add(normalized_name)
            validated_handlers.append((handler, normalized_name))

        self._stage_handlers = tuple(validated_handlers)
        self._lifecycle_manager_factory = lifecycle_manager_factory

    def execute(
        self,
        context: WorkflowContext | None = None,
        observer: WorkflowExecutionObserver | None = None,
    ) -> WorkflowResult:
        """Execute all stages sequentially using one shared context."""
        if context is None:
            context = WorkflowContext()
        elif not isinstance(context, WorkflowContext):
            raise TypeError("Context must be a WorkflowContext or None.")

        if observer is not None:
            if not isinstance(observer, WorkflowExecutionObserver):
                raise TypeError(
                    "Observer must implement WorkflowExecutionObserver."
                )

            if self._lifecycle_manager_factory is None:
                raise ValueError(
                    "An observer requires a configured lifecycle manager factory."
                )

        lifecycle_manager = (
            self._lifecycle_manager_factory.create(context)
            if self._lifecycle_manager_factory is not None
            else None
        )

        if observer is not None:
            observer.on_workflow_created(
                context.workflow_id,
                lifecycle_manager.created_at,
            )

        if lifecycle_manager is not None:
            lifecycle_manager.start()

        if observer is not None:
            observer.on_workflow_started(
                context.workflow_id,
                lifecycle_manager.updated_at,
            )

        stage_results: list[WorkflowStageResult] = []

        for stage_order, (handler, stage_name) in enumerate(
            self._stage_handlers,
            start=1,
        ):
            stage_started_at = (
                datetime.now(timezone.utc)
                if observer is not None
                else None
            )

            if observer is not None:
                observer.on_stage_started(
                    stage_name,
                    stage_order,
                    stage_started_at,
                )

            try:
                output = handler.execute(context)
            except Exception as exc:
                stage_error = str(exc).strip() or type(exc).__name__
                stage_finished_at = (
                    datetime.now(timezone.utc)
                    if observer is not None
                    else None
                )

                stage_results.append(
                    WorkflowStageResult(
                        stage_name=stage_name,
                        status=WorkflowStageStatus.FAILED,
                        error=stage_error,
                    )
                )

                result_error = f"Stage '{stage_name}' failed: {stage_error}"

                if lifecycle_manager is not None:
                    lifecycle_manager.fail(result_error)

                if observer is not None:
                    observer.on_stage_failed(
                        stage_name,
                        stage_order,
                        stage_finished_at,
                        stage_error,
                    )
                    observer.on_workflow_failed(
                        context.workflow_id,
                        lifecycle_manager.updated_at,
                        result_error,
                    )

                return WorkflowResult(
                    workflow_id=context.workflow_id,
                    status=WorkflowStatus.FAILED,
                    stage_results=tuple(stage_results),
                    error=result_error,
                )

            if isinstance(output, WorkflowStageOutcome):
                if output.status is WorkflowStageStatus.FAILED:
                    stage_error = output.error
                    stage_finished_at = (
                        datetime.now(timezone.utc)
                        if observer is not None
                        else None
                    )

                    stage_results.append(
                        WorkflowStageResult(
                            stage_name=stage_name,
                            status=WorkflowStageStatus.FAILED,
                            error=stage_error,
                        )
                    )

                    result_error = (
                        f"Stage '{stage_name}' failed: {stage_error}"
                    )

                    if lifecycle_manager is not None:
                        lifecycle_manager.fail(result_error)

                    if observer is not None:
                        observer.on_stage_failed(
                            stage_name,
                            stage_order,
                            stage_finished_at,
                            stage_error,
                        )
                        observer.on_workflow_failed(
                            context.workflow_id,
                            lifecycle_manager.updated_at,
                            result_error,
                        )

                    return WorkflowResult(
                        workflow_id=context.workflow_id,
                        status=WorkflowStatus.FAILED,
                        stage_results=tuple(stage_results),
                        error=result_error,
                    )

                stage_output = output.output
            else:
                stage_output = output

            stage_results.append(
                WorkflowStageResult(
                    stage_name=stage_name,
                    status=WorkflowStageStatus.COMPLETED,
                    output=stage_output,
                )
            )

            if observer is not None:
                observer.on_stage_completed(
                    stage_name,
                    stage_order,
                    datetime.now(timezone.utc),
                )

        if lifecycle_manager is not None:
            lifecycle_manager.complete()

        if observer is not None:
            observer.on_workflow_completed(
                context.workflow_id,
                lifecycle_manager.updated_at,
            )

        return WorkflowResult(
            workflow_id=context.workflow_id,
            status=WorkflowStatus.COMPLETED,
            stage_results=tuple(stage_results),
        )
