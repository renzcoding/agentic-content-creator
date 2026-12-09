"""Define the contract for executable workflow stages."""

from abc import ABC, abstractmethod

from app.workflows.workflow_context import WorkflowContext


class WorkflowStageHandler(ABC):
    """Define the interface implemented by workflow stage handlers."""

    @property
    @abstractmethod
    def stage_name(self) -> str:
        """Return the stable name identifying this workflow stage."""
        raise NotImplementedError

    @abstractmethod
    def execute(self, context: WorkflowContext) -> object | None:
        """Execute the stage using the shared workflow context."""
        raise NotImplementedError
