"""Manage workflow lifecycle state transitions."""

from datetime import datetime, timezone
from uuid import uuid4

from app.workflows.workflow_context import WorkflowContext
from app.workflows.workflow_status import WorkflowStatus
from app.workflows.workflow_status_transition_policy import (
    WorkflowStatusTransitionPolicy,
)


class WorkflowLifecycleManager:
    """Manage lifecycle state without executing workflow stages."""

    def __init__(
        self,
        context: WorkflowContext | None = None,
        transition_policy: WorkflowStatusTransitionPolicy | None = None,
    ) -> None:
        """Initialize workflow lifecycle state."""
        if context is not None and not isinstance(context, WorkflowContext):
            raise TypeError("Context must be a WorkflowContext.")

        if transition_policy is None:
            transition_policy = WorkflowStatusTransitionPolicy()
        elif not isinstance(
            transition_policy,
            WorkflowStatusTransitionPolicy,
        ):
            raise TypeError(
                "Transition policy must be a WorkflowStatusTransitionPolicy."
            )

        self._workflow_id = (
            context.workflow_id if context is not None else str(uuid4())
        )
        self._transition_policy = transition_policy
        self._status = WorkflowStatus.PENDING
        self._error: str | None = None
        self._created_at = datetime.now(timezone.utc)
        self._updated_at = self._created_at

    @property
    def workflow_id(self) -> str:
        """Return the workflow identifier."""
        return self._workflow_id

    @property
    def status(self) -> WorkflowStatus:
        """Return the current workflow status."""
        return self._status

    @property
    def error(self) -> str | None:
        """Return the workflow failure error, if any."""
        return self._error

    @property
    def created_at(self) -> datetime:
        """Return the workflow creation timestamp."""
        return self._created_at

    @property
    def updated_at(self) -> datetime:
        """Return the latest lifecycle transition timestamp."""
        return self._updated_at

    def start(self) -> None:
        """Move a pending workflow into execution."""
        self._transition_to(WorkflowStatus.IN_PROGRESS)

    def complete(self) -> None:
        """Mark an in-progress workflow as completed."""
        self._transition_to(WorkflowStatus.COMPLETED)

    def fail(self, error: str) -> None:
        """Mark an in-progress workflow as failed."""
        if not isinstance(error, str) or not error.strip():
            raise ValueError("Workflow failure error must not be empty.")

        self._transition_to(
            WorkflowStatus.FAILED,
            error=error.strip(),
        )

    def cancel(self) -> None:
        """Cancel a workflow when its current state allows cancellation."""
        self._transition_to(WorkflowStatus.CANCELLED)

    def request_human_review(self) -> None:
        """Pause an in-progress workflow for human review."""
        self._transition_to(WorkflowStatus.NEEDS_HUMAN_REVIEW)

    def resume(self) -> None:
        """Resume a workflow after human review."""
        if self._status != WorkflowStatus.NEEDS_HUMAN_REVIEW:
            raise ValueError(
                "Only workflows awaiting human review can be resumed."
            )

        self._transition_to(WorkflowStatus.IN_PROGRESS)

    def _transition_to(
        self,
        target_status: WorkflowStatus,
        error: str | None = None,
    ) -> None:
        """Validate and apply a lifecycle transition atomically."""
        self._transition_policy.validate_transition(
            self._status,
            target_status,
        )

        self._status = target_status
        self._error = error
        self._updated_at = datetime.now(timezone.utc)
