"""Persist workflow lifecycle events through the repository abstraction."""

from datetime import datetime, timezone

from app.application.workflow_checkpoint_snapshot_builder import (
    WorkflowCheckpointSnapshotBuilder,
)

from app.workflows.base_workflow_execution_repository import (
    BaseWorkflowExecutionRepository,
)
from app.workflows.execution_attempt import ExecutionAttempt
from app.workflows.stage_execution_record import StageExecutionRecord
from app.workflows.workflow_context import WorkflowContext
from app.workflows.workflow_checkpoint import WorkflowCheckpoint
from app.workflows.workflow_execution import WorkflowExecution
from app.workflows.workflow_stage_status import WorkflowStageStatus
from app.workflows.workflow_status import WorkflowStatus


class WorkflowExecutionPersistenceObserver:
    """Translate workflow observer events into persistence operations."""

    def __init__(
        self,
        context: WorkflowContext,
        repository: BaseWorkflowExecutionRepository,
        snapshot_builder: WorkflowCheckpointSnapshotBuilder | None = None,
    ) -> None:
        """Initialize isolated persistence state for one workflow."""
        if not isinstance(context, WorkflowContext):
            raise TypeError("Context must be a WorkflowContext.")

        if not isinstance(repository, BaseWorkflowExecutionRepository):
            raise TypeError(
                "Repository must implement BaseWorkflowExecutionRepository."
            )

        self._context = context
        self._repository = repository
        if snapshot_builder is None:
            snapshot_builder = WorkflowCheckpointSnapshotBuilder()
        elif not isinstance(
            snapshot_builder,
            WorkflowCheckpointSnapshotBuilder,
        ):
            raise TypeError(
                "Snapshot builder must be a "
                "WorkflowCheckpointSnapshotBuilder or None."
            )
        self._snapshot_builder = snapshot_builder
        self._checkpoint_sequence = 0
        self._execution: WorkflowExecution | None = None
        self._attempt: ExecutionAttempt | None = None
        self._stage_records: dict[int, StageExecutionRecord] = {}

    def _require_execution(self) -> WorkflowExecution:
        if self._execution is None:
            raise RuntimeError("Workflow execution has not been created.")
        return self._execution

    def _require_attempt(self) -> ExecutionAttempt:
        if self._attempt is None:
            raise RuntimeError("Workflow execution attempt has not started.")
        return self._attempt

    def on_workflow_created(
        self,
        workflow_id: str,
        created_at: datetime,
    ) -> None:
        """Persist the initial PENDING workflow execution."""
        if workflow_id != self._context.workflow_id:
            raise ValueError("Workflow ID does not match the execution context.")

        if self._execution is not None:
            raise RuntimeError("Workflow execution has already been created.")

        execution = WorkflowExecution(
            workflow_id=workflow_id,
            status=WorkflowStatus.PENDING,
            created_at=created_at,
            updated_at=created_at,
            metadata=self._context.metadata,
        )
        self._repository.save(execution)
        self._execution = execution

    def on_workflow_started(
        self,
        workflow_id: str,
        started_at: datetime,
    ) -> None:
        """Persist the running workflow and its initial attempt."""
        execution = self._require_execution()

        if workflow_id != execution.workflow_id:
            raise ValueError("Workflow ID does not match the persisted execution.")

        if self._attempt is not None:
            raise RuntimeError("Workflow execution attempt already exists.")

        started_execution = WorkflowExecution(
            workflow_id=execution.workflow_id,
            status=WorkflowStatus.IN_PROGRESS,
            created_at=execution.created_at,
            updated_at=started_at,
            metadata=execution.metadata,
        )
        attempt = ExecutionAttempt(
            workflow_id=workflow_id,
            attempt_number=1,
            status=WorkflowStatus.IN_PROGRESS,
            started_at=started_at,
        )

        self._repository.start_execution_attempt(
            started_execution,
            attempt,
        )
        self._execution = started_execution
        self._attempt = attempt

    def on_stage_started(
        self,
        stage_name: str,
        stage_order: int,
        started_at: datetime,
    ) -> None:
        """Persist a stage before its handler is invoked."""
        attempt = self._require_attempt()

        if stage_order in self._stage_records:
            raise RuntimeError("Stage order has already been persisted.")

        record = StageExecutionRecord(
            execution_id=attempt.execution_id,
            stage_name=stage_name,
            stage_order=stage_order,
            status=WorkflowStageStatus.IN_PROGRESS,
            started_at=started_at,
        )
        self._repository.save_stage_record(record)
        self._stage_records[stage_order] = record

    def on_stage_completed(
        self,
        stage_name: str,
        stage_order: int,
        finished_at: datetime,
    ) -> None:
        """Persist a completed stage while preserving its identity."""
        self._update_stage(
            stage_name=stage_name,
            stage_order=stage_order,
            status=WorkflowStageStatus.COMPLETED,
            finished_at=finished_at,
        )
        self._save_checkpoint(self._stage_records[stage_order])

    def _save_checkpoint(self, stage_record: StageExecutionRecord) -> None:
        """Persist a checkpoint after its completed stage record."""
        attempt = self._require_attempt()
        payload = self._snapshot_builder.build(self._context)
        checkpoint = WorkflowCheckpoint(
            execution_id=attempt.execution_id,
            stage_order=stage_record.stage_order,
            stage_name=stage_record.stage_name,
            checkpoint_sequence=self._checkpoint_sequence + 1,
            schema_version=1,
            payload=payload,
            created_at=datetime.now(timezone.utc),
        )
        self._repository.save_checkpoint(checkpoint)
        self._checkpoint_sequence = checkpoint.checkpoint_sequence

    def on_stage_failed(
        self,
        stage_name: str,
        stage_order: int,
        finished_at: datetime,
        error: str,
    ) -> None:
        """Persist a failed stage and its original stage-level error."""
        self._update_stage(
            stage_name=stage_name,
            stage_order=stage_order,
            status=WorkflowStageStatus.FAILED,
            finished_at=finished_at,
            error=error,
        )

    def _update_stage(
        self,
        stage_name: str,
        stage_order: int,
        status: WorkflowStageStatus,
        finished_at: datetime,
        error: str | None = None,
    ) -> None:
        attempt = self._require_attempt()
        previous = self._stage_records.get(stage_order)

        if previous is None:
            raise RuntimeError("Stage execution record does not exist.")

        if previous.stage_name != stage_name:
            raise ValueError("Stage name does not match its persisted identity.")

        record = StageExecutionRecord(
            execution_id=attempt.execution_id,
            stage_name=previous.stage_name,
            stage_order=previous.stage_order,
            status=status,
            started_at=previous.started_at,
            finished_at=finished_at,
            error=error,
        )
        self._repository.save_stage_record(record)
        self._stage_records[stage_order] = record

    def on_workflow_completed(
        self,
        workflow_id: str,
        finished_at: datetime,
    ) -> None:
        """Atomically finalize a successfully completed workflow."""
        self._finalize(
            workflow_id=workflow_id,
            status=WorkflowStatus.COMPLETED,
            finished_at=finished_at,
            error=None,
        )

    def on_workflow_failed(
        self,
        workflow_id: str,
        finished_at: datetime,
        error: str,
    ) -> None:
        """Atomically finalize a failed workflow."""
        self._finalize(
            workflow_id=workflow_id,
            status=WorkflowStatus.FAILED,
            finished_at=finished_at,
            error=error,
        )

    def _finalize(
        self,
        workflow_id: str,
        status: WorkflowStatus,
        finished_at: datetime,
        error: str | None,
    ) -> None:
        execution = self._require_execution()
        attempt = self._require_attempt()

        if workflow_id != execution.workflow_id:
            raise ValueError("Workflow ID does not match the persisted execution.")

        if attempt.workflow_id != workflow_id:
            raise ValueError("Attempt does not belong to this workflow.")

        final_execution = WorkflowExecution(
            workflow_id=execution.workflow_id,
            status=status,
            created_at=execution.created_at,
            updated_at=finished_at,
            metadata=execution.metadata,
        )
        final_attempt = ExecutionAttempt(
            workflow_id=attempt.workflow_id,
            attempt_number=attempt.attempt_number,
            execution_id=attempt.execution_id,
            status=status,
            started_at=attempt.started_at,
            finished_at=finished_at,
            error=error,
        )

        self._repository.finalize_execution(
            final_execution,
            final_attempt,
        )
        self._execution = final_execution
        self._attempt = final_attempt
