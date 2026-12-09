"""Provide immutable workflow stage results."""

from dataclasses import dataclass

from app.workflows.workflow_stage_status import WorkflowStageStatus


@dataclass(frozen=True)
class WorkflowStageResult:
    """Represent the outcome and artifacts of one workflow stage."""

    stage_name: str
    status: WorkflowStageStatus
    output: object | None = None
    error: str | None = None

    def __post_init__(self) -> None:
        """Validate workflow stage result data."""
        if not isinstance(self.stage_name, str):
            raise TypeError("Stage name must be a string.")

        normalized_name = self.stage_name.strip()
        if not normalized_name:
            raise ValueError("Stage name must not be empty.")
        object.__setattr__(self, "stage_name", normalized_name)

        if not isinstance(self.status, WorkflowStageStatus):
            raise TypeError(
                "Status must be a WorkflowStageStatus."
            )

        if self.error is not None:
            if not isinstance(self.error, str):
                raise TypeError("Error must be a string or None.")

            normalized_error = self.error.strip()
            if not normalized_error:
                raise ValueError("Error must not be empty.")
            object.__setattr__(self, "error", normalized_error)

        if self.status is WorkflowStageStatus.FAILED:
            if self.error is None:
                raise ValueError("A failed stage must contain an error.")

        elif self.error is not None:
            raise ValueError(
                "Only a failed stage may contain an error."
            )
