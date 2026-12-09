"""Provide immutable explicit outcomes for workflow stage execution."""

from dataclasses import dataclass

from app.workflows.workflow_stage_status import WorkflowStageStatus


@dataclass(frozen=True)
class WorkflowStageOutcome:
    """Represent a terminal outcome returned by a workflow stage handler."""

    status: WorkflowStageStatus
    output: object | None = None
    error: str | None = None

    def __post_init__(self) -> None:
        """Validate the terminal workflow stage outcome."""
        if not isinstance(self.status, WorkflowStageStatus):
            raise TypeError("Status must be a WorkflowStageStatus.")

        if self.status not in {
            WorkflowStageStatus.COMPLETED,
            WorkflowStageStatus.FAILED,
        }:
            raise ValueError(
                "Outcome status must be COMPLETED or FAILED."
            )

        if self.error is not None:
            if not isinstance(self.error, str):
                raise TypeError("Error must be a string or None.")

            normalized_error = self.error.strip()
            if not normalized_error:
                raise ValueError("Error must not be empty.")

            object.__setattr__(self, "error", normalized_error)

        if self.status is WorkflowStageStatus.COMPLETED:
            if self.error is not None:
                raise ValueError(
                    "A completed outcome must not contain an error."
                )
        else:
            if self.error is None:
                raise ValueError(
                    "A failed outcome must contain an error."
                )

            if self.output is not None:
                raise ValueError(
                    "A failed outcome must not contain output."
                )
