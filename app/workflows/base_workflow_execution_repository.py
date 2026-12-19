"""Define the workflow execution persistence repository contract."""

from abc import ABC, abstractmethod

from app.workflows.execution_attempt import ExecutionAttempt
from app.workflows.stage_execution_record import StageExecutionRecord
from app.workflows.workflow_execution import WorkflowExecution


class BaseWorkflowExecutionRepository(ABC):
    """Abstract contract for workflow execution persistence."""

    @abstractmethod
    def save(self, execution: WorkflowExecution) -> None:
        """Insert or update a workflow execution."""
        raise NotImplementedError

    @abstractmethod
    def get_by_id(self, workflow_id: str) -> WorkflowExecution | None:
        """Retrieve a workflow execution by its identifier."""
        raise NotImplementedError

    @abstractmethod
    def list_all(self) -> list[WorkflowExecution]:
        """Return all workflow executions in deterministic order."""
        raise NotImplementedError

    @abstractmethod
    def start_execution_attempt(
        self,
        execution: WorkflowExecution,
        attempt: ExecutionAttempt,
    ) -> None:
        """Atomically start a workflow execution and its initial attempt."""
        raise NotImplementedError

    @abstractmethod
    def save_attempt(self, attempt: ExecutionAttempt) -> None:
        """Insert a new immutable execution attempt."""
        raise NotImplementedError

    @abstractmethod
    def get_attempt_by_id(
        self,
        execution_id: str,
    ) -> ExecutionAttempt | None:
        """Retrieve an execution attempt by its identifier."""
        raise NotImplementedError

    @abstractmethod
    def get_attempts(
        self,
        workflow_id: str,
    ) -> list[ExecutionAttempt]:
        """Return attempts ordered by attempt number."""
        raise NotImplementedError

    @abstractmethod
    def finalize_execution(
        self,
        execution: WorkflowExecution,
        attempt: ExecutionAttempt,
    ) -> None:
        """Atomically finalize a workflow execution and its attempt."""
        raise NotImplementedError

    @abstractmethod
    def save_stage_record(self, record: StageExecutionRecord) -> None:
        """Insert or update a stage execution record."""
        raise NotImplementedError

    @abstractmethod
    def get_stage_records(
        self,
        execution_id: str,
    ) -> list[StageExecutionRecord]:
        """Return stage records ordered by stage order."""
        raise NotImplementedError
