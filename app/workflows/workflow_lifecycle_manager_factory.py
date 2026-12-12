"""Create isolated workflow lifecycle manager instances."""

from app.workflows.workflow_context import WorkflowContext
from app.workflows.workflow_lifecycle_manager import WorkflowLifecycleManager
from app.workflows.workflow_status_transition_policy import (
    WorkflowStatusTransitionPolicy,
)


class WorkflowLifecycleManagerFactory:
    """Create a fresh lifecycle manager for each workflow execution."""

    def __init__(
        self,
        transition_policy: WorkflowStatusTransitionPolicy | None = None,
    ) -> None:
        """Initialize the factory with an optional shared transition policy."""
        if transition_policy is not None and not isinstance(
            transition_policy,
            WorkflowStatusTransitionPolicy,
        ):
            raise TypeError(
                "Transition policy must be a WorkflowStatusTransitionPolicy."
            )

        self._transition_policy = transition_policy

    def create(
        self,
        context: WorkflowContext,
    ) -> WorkflowLifecycleManager:
        """Create a new lifecycle manager bound to the given context."""
        if not isinstance(context, WorkflowContext):
            raise TypeError("Context must be a WorkflowContext.")

        return WorkflowLifecycleManager(
            context=context,
            transition_policy=self._transition_policy,
        )
