"""Provide immutable workflow execution results."""

from dataclasses import dataclass, field
from uuid import UUID, uuid4

from app.workflows.workflow_stage_result import WorkflowStageResult
from app.workflows.workflow_stage_status import WorkflowStageStatus
from app.workflows.workflow_status import WorkflowStatus


@dataclass(frozen=True)
class WorkflowResult:
    """Represent the outcome of a complete workflow execution."""

    status: WorkflowStatus
    stage_results: tuple[WorkflowStageResult, ...] = ()
    workflow_id: str = field(default_factory=lambda: str(uuid4()))
    error: str | None = None

    def __post_init__(self) -> None:
        """Validate workflow result data."""
        if not isinstance(self.workflow_id, str):
            raise TypeError("Workflow ID must be a string.")

        try:
            parsed_id = UUID(self.workflow_id)
        except (ValueError, TypeError, AttributeError):
            raise ValueError("Workflow ID must be a valid UUID v4.") from None

        if parsed_id.version != 4:
            raise ValueError("Workflow ID must be a valid UUID v4.")

        object.__setattr__(self, "workflow_id", str(parsed_id))

        if not isinstance(self.status, WorkflowStatus):
            raise TypeError("Status must be a WorkflowStatus.")

        if not isinstance(self.stage_results, tuple):
            raise TypeError("Stage results must be a tuple.")

        if any(
            not isinstance(result, WorkflowStageResult)
            for result in self.stage_results
        ):
            raise TypeError(
                "Every stage result must be a WorkflowStageResult."
            )

        if any(
            result.status is WorkflowStageStatus.FAILED
            for result in self.stage_results
        ) and self.status is not WorkflowStatus.FAILED:
            raise ValueError(
                "A workflow with a failed stage must have FAILED status."
            )

        if self.status is WorkflowStatus.COMPLETED:
            if any(
                result.status
                not in (
                    WorkflowStageStatus.COMPLETED,
                    WorkflowStageStatus.SKIPPED,
                )
                for result in self.stage_results
            ):
                raise ValueError(
                    "A completed workflow may only contain completed "
                    "or skipped stages."
                )

        if self.error is not None:
            if not isinstance(self.error, str):
                raise TypeError("Error must be a string or None.")

            normalized_error = self.error.strip()
            if not normalized_error:
                raise ValueError("Error must not be empty.")
            object.__setattr__(self, "error", normalized_error)

        if self.status is WorkflowStatus.FAILED:
            if self.error is None:
                raise ValueError("A failed workflow must contain an error.")

        elif self.error is not None:
            raise ValueError(
                "Only a failed workflow may contain an error."
            )
