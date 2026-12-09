"""Orchestrate sequential workflow stage execution."""

from collections.abc import Iterable

from app.workflows.workflow_context import WorkflowContext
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
    ) -> None:
        """Initialize the orchestrator with an ordered handler collection."""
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

    def execute(
        self,
        context: WorkflowContext | None = None,
    ) -> WorkflowResult:
        """Execute all stages sequentially using one shared context."""
        if context is None:
            context = WorkflowContext()
        elif not isinstance(context, WorkflowContext):
            raise TypeError("Context must be a WorkflowContext or None.")

        stage_results: list[WorkflowStageResult] = []

        for handler, stage_name in self._stage_handlers:

            try:
                output = handler.execute(context)
            except Exception as exc:
                error = str(exc).strip() or type(exc).__name__

                stage_results.append(
                    WorkflowStageResult(
                        stage_name=stage_name,
                        status=WorkflowStageStatus.FAILED,
                        error=error,
                    )
                )

                return WorkflowResult(
                    workflow_id=context.workflow_id,
                    status=WorkflowStatus.FAILED,
                    stage_results=tuple(stage_results),
                    error=f"Stage '{stage_name}' failed: {error}",
                )

            if isinstance(output, WorkflowStageOutcome):
                if output.status is WorkflowStageStatus.FAILED:
                    stage_results.append(
                        WorkflowStageResult(
                            stage_name=stage_name,
                            status=WorkflowStageStatus.FAILED,
                            error=output.error,
                        )
                    )

                    return WorkflowResult(
                        workflow_id=context.workflow_id,
                        status=WorkflowStatus.FAILED,
                        stage_results=tuple(stage_results),
                        error=(
                            f"Stage '{stage_name}' failed: {output.error}"
                        ),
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

        return WorkflowResult(
            workflow_id=context.workflow_id,
            status=WorkflowStatus.COMPLETED,
            stage_results=tuple(stage_results),
        )
