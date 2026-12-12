"""Define valid workflow lifecycle status transitions."""

from types import MappingProxyType

from app.workflows.workflow_status import WorkflowStatus


class WorkflowStatusTransitionPolicy:
    """Validate allowed transitions between workflow statuses."""

    _ALLOWED_TRANSITIONS = MappingProxyType({
        WorkflowStatus.PENDING: frozenset({
            WorkflowStatus.IN_PROGRESS,
            WorkflowStatus.CANCELLED,
        }),
        WorkflowStatus.IN_PROGRESS: frozenset({
            WorkflowStatus.COMPLETED,
            WorkflowStatus.FAILED,
            WorkflowStatus.CANCELLED,
            WorkflowStatus.NEEDS_HUMAN_REVIEW,
        }),
        WorkflowStatus.NEEDS_HUMAN_REVIEW: frozenset({
            WorkflowStatus.IN_PROGRESS,
            WorkflowStatus.CANCELLED,
        }),
        WorkflowStatus.COMPLETED: frozenset(),
        WorkflowStatus.FAILED: frozenset(),
        WorkflowStatus.CANCELLED: frozenset(),
    })

    def can_transition(
        self,
        current_status: WorkflowStatus,
        target_status: WorkflowStatus,
    ) -> bool:
        """Return whether a workflow status transition is allowed."""
        self._validate_status_types(current_status, target_status)

        return target_status in self._ALLOWED_TRANSITIONS[current_status]

    def validate_transition(
        self,
        current_status: WorkflowStatus,
        target_status: WorkflowStatus,
    ) -> None:
        """Raise ValueError when a workflow transition is not allowed."""
        if not self.can_transition(current_status, target_status):
            raise ValueError(
                "Workflow status transition from "
                f"'{current_status.value}' to '{target_status.value}' "
                "is not allowed."
            )

    @staticmethod
    def _validate_status_types(
        current_status: WorkflowStatus,
        target_status: WorkflowStatus,
    ) -> None:
        """Validate workflow status arguments."""
        if not isinstance(current_status, WorkflowStatus):
            raise TypeError("Current status must be a WorkflowStatus.")

        if not isinstance(target_status, WorkflowStatus):
            raise TypeError("Target status must be a WorkflowStatus.")
