"""Domain model for persisted workflow stage execution records."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.workflows.workflow_stage_status import WorkflowStageStatus


@dataclass(frozen=True)
class StageExecutionRecord:
    """Immutable record describing one stage within an execution attempt."""

    execution_id: str
    stage_name: str
    stage_order: int
    status: WorkflowStageStatus
    started_at: datetime
    finished_at: datetime | None = None
    error: str | None = None

    def __post_init__(self):
        self._validate_execution_id()
        self._validate_stage_name()
        self._validate_stage_order()
        self._validate_status()
        self._validate_timestamp("started_at", self.started_at)

        if self.finished_at is not None:
            self._validate_timestamp("finished_at", self.finished_at)

        terminal_statuses = {
            WorkflowStageStatus.COMPLETED,
            WorkflowStageStatus.FAILED,
            WorkflowStageStatus.SKIPPED,
        }

        if self.status in terminal_statuses and self.finished_at is None:
            raise ValueError(
                "A terminal stage record must contain finished_at."
            )

        if self.status not in terminal_statuses and self.finished_at is not None:
            raise ValueError(
                "A non-terminal stage record cannot contain finished_at."
            )

        if self.finished_at is not None:
            if self.finished_at < self.started_at:
                raise ValueError(
                    "finished_at cannot precede started_at."
                )

        self._validate_error()

    def _validate_execution_id(self):
        if not isinstance(self.execution_id, str):
            raise ValueError("execution_id must be a UUID string.")

        try:
            parsed = UUID(self.execution_id)
        except (ValueError, AttributeError):
            raise ValueError("execution_id must be a valid UUID.") from None

        if parsed.version != 4:
            raise ValueError("execution_id must be a UUID v4.")

        object.__setattr__(self, "execution_id", str(parsed))

    def _validate_stage_name(self):
        if not isinstance(self.stage_name, str):
            raise TypeError("stage_name must be a string.")

        normalized = self.stage_name.strip()
        if not normalized:
            raise ValueError("stage_name cannot be empty.")

        object.__setattr__(self, "stage_name", normalized)

    def _validate_stage_order(self):
        if isinstance(self.stage_order, bool) or not isinstance(
            self.stage_order, int
        ):
            raise TypeError("stage_order must be an integer.")

        if self.stage_order <= 0:
            raise ValueError("stage_order must be positive.")

    def _validate_status(self):
        if not isinstance(self.status, WorkflowStageStatus):
            raise TypeError(
                "status must be a WorkflowStageStatus value."
            )

    @staticmethod
    def _validate_timestamp(name, value):
        if not isinstance(value, datetime):
            raise TypeError(f"{name} must be a datetime.")

        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{name} must be timezone-aware.")

    def _validate_error(self):
        if self.error is None:
            if self.status is WorkflowStageStatus.FAILED:
                raise ValueError(
                    "A failed stage record must contain an error."
                )
            return

        if not isinstance(self.error, str):
            raise TypeError("error must be a string or None.")

        normalized = self.error.strip()
        if not normalized:
            raise ValueError("error cannot be empty.")

        if self.status is not WorkflowStageStatus.FAILED:
            raise ValueError(
                "Only a failed stage record may contain an error."
            )

        object.__setattr__(self, "error", normalized)
