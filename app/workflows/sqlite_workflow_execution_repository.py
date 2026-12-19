"""SQLite persistence adapter for workflow execution records."""

import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

from app.infrastructure.persistence.sqlite.sqlite_workflow_schema_migrator import (
    SQLiteWorkflowSchemaMigrator,
)
from app.workflows.base_workflow_execution_repository import (
    BaseWorkflowExecutionRepository,
)
from app.workflows.execution_attempt import ExecutionAttempt
from app.workflows.stage_execution_record import StageExecutionRecord
from app.workflows.workflow_execution import WorkflowExecution
from app.workflows.workflow_checkpoint import WorkflowCheckpoint
from app.workflows.workflow_stage_status import WorkflowStageStatus
from app.workflows.workflow_status import WorkflowStatus
from app.workflows.workflow_status_transition_policy import (
    WorkflowStatusTransitionPolicy,
)


class SQLiteWorkflowExecutionRepository(
    BaseWorkflowExecutionRepository
):
    """Persist workflow executions and their records in SQLite."""

    def __init__(
        self,
        database_path: str = "outputs/workflow_executions.db",
    ) -> None:
        """Initialize the database and create its schema."""
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)

        self.schema_migrator = SQLiteWorkflowSchemaMigrator()

        with self._connect() as connection:
            self.schema_migrator.initialize(connection)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        """Open a connection with foreign-key enforcement enabled."""
        with closing(sqlite3.connect(self.database_path)) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            with connection:
                yield connection

    @staticmethod
    def _serialize_datetime(value: datetime) -> str:
        """Serialize a timezone-aware datetime as ISO 8601."""
        return value.isoformat()

    @staticmethod
    def _deserialize_datetime(value: str) -> datetime:
        """Deserialize an ISO 8601 datetime."""
        return datetime.fromisoformat(value)

    @staticmethod
    def _serialize_metadata(metadata: dict[str, object]) -> str:
        """Serialize JSON-compatible metadata."""
        try:
            return json.dumps(
                metadata,
                ensure_ascii=False,
                sort_keys=True,
            )
        except (TypeError, ValueError) as error:
            raise ValueError(
                "Workflow metadata must contain only JSON-compatible values."
            ) from error

    @staticmethod
    def _deserialize_metadata(value: str) -> dict[str, object]:
        """Deserialize workflow metadata."""
        metadata = json.loads(value)
        if not isinstance(metadata, dict):
            raise ValueError("Persisted workflow metadata must be a dictionary.")
        return metadata

    @classmethod
    def _execution_from_row(cls, row: tuple) -> WorkflowExecution:
        """Reconstruct a workflow execution from a database row."""
        return WorkflowExecution(
            workflow_id=row[0],
            status=WorkflowStatus(row[1]),
            created_at=cls._deserialize_datetime(row[2]),
            updated_at=cls._deserialize_datetime(row[3]),
            metadata=cls._deserialize_metadata(row[4]),
        )

    def save(self, execution: WorkflowExecution) -> None:
        """Insert or update a workflow execution."""
        metadata_json = self._serialize_metadata(execution.metadata)

        with self._connect() as connection:
            existing = connection.execute(
                """
                SELECT created_at
                FROM workflow_executions
                WHERE workflow_id = ?
                """,
                (execution.workflow_id,),
            ).fetchone()

            if existing is None:
                connection.execute(
                    """
                    INSERT INTO workflow_executions (
                        workflow_id, status, created_at,
                        updated_at, metadata_json
                    )
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        execution.workflow_id,
                        execution.status.value,
                        self._serialize_datetime(execution.created_at),
                        self._serialize_datetime(execution.updated_at),
                        metadata_json,
                    ),
                )
                return

            persisted_created_at = self._deserialize_datetime(existing[0])
            if persisted_created_at != execution.created_at:
                raise ValueError(
                    "Workflow execution created_at cannot be changed."
                )

            connection.execute(
                """
                UPDATE workflow_executions
                SET status = ?, updated_at = ?, metadata_json = ?
                WHERE workflow_id = ?
                """,
                (
                    execution.status.value,
                    self._serialize_datetime(execution.updated_at),
                    metadata_json,
                    execution.workflow_id,
                ),
            )

    def get_by_id(self, workflow_id: str) -> WorkflowExecution | None:
        """Retrieve a workflow execution by its identifier."""
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT workflow_id, status, created_at,
                       updated_at, metadata_json
                FROM workflow_executions
                WHERE workflow_id = ?
                """,
                (workflow_id,),
            ).fetchone()

        if row is None:
            return None

        return self._execution_from_row(row)

    def list_all(self) -> list[WorkflowExecution]:
        """Return all workflow executions in deterministic order."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT workflow_id, status, created_at,
                       updated_at, metadata_json
                FROM workflow_executions
                ORDER BY created_at ASC, workflow_id ASC
                """
            ).fetchall()

        return [self._execution_from_row(row) for row in rows]

    @classmethod
    def _attempt_from_row(cls, row: tuple) -> ExecutionAttempt:
        """Reconstruct an execution attempt from a database row."""
        return ExecutionAttempt(
            execution_id=row[0],
            workflow_id=row[1],
            attempt_number=row[2],
            status=WorkflowStatus(row[3]),
            started_at=cls._deserialize_datetime(row[4]),
            finished_at=(
                cls._deserialize_datetime(row[5])
                if row[5] is not None
                else None
            ),
            error=row[6],
        )

    def start_execution_attempt(
        self,
        execution: WorkflowExecution,
        attempt: ExecutionAttempt,
    ) -> None:
        """Atomically start a workflow execution and its initial attempt."""
        if not isinstance(execution, WorkflowExecution):
            raise TypeError("Execution must be a WorkflowExecution.")

        if not isinstance(attempt, ExecutionAttempt):
            raise TypeError("Attempt must be an ExecutionAttempt.")

        if execution.status is not WorkflowStatus.IN_PROGRESS:
            raise ValueError("Started workflow execution must be IN_PROGRESS.")

        if attempt.status is not WorkflowStatus.IN_PROGRESS:
            raise ValueError("Initial execution attempt must be IN_PROGRESS.")

        if attempt.attempt_number != 1:
            raise ValueError("Initial execution attempt number must be 1.")

        if attempt.workflow_id != execution.workflow_id:
            raise ValueError(
                "Workflow and attempt must belong to the same workflow."
            )

        if execution.updated_at != attempt.started_at:
            raise ValueError(
                "Workflow updated_at must match attempt started_at."
            )

        metadata_json = self._serialize_metadata(execution.metadata)
        transition_policy = WorkflowStatusTransitionPolicy()

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")

            persisted_execution = connection.execute(
                """
                SELECT status, created_at
                FROM workflow_executions
                WHERE workflow_id = ?
                """,
                (execution.workflow_id,),
            ).fetchone()

            if persisted_execution is None:
                raise ValueError("Workflow execution does not exist.")

            persisted_status = WorkflowStatus(persisted_execution[0])
            transition_policy.validate_transition(
                persisted_status,
                WorkflowStatus.IN_PROGRESS,
            )

            if persisted_status is not WorkflowStatus.PENDING:
                raise ValueError(
                    "Workflow execution must be PENDING before it starts."
                )

            if (
                self._deserialize_datetime(persisted_execution[1])
                != execution.created_at
            ):
                raise ValueError(
                    "Workflow execution created_at cannot be changed."
                )

            existing_attempt = connection.execute(
                """
                SELECT execution_id
                FROM execution_attempts
                WHERE workflow_id = ?
                LIMIT 1
                """,
                (execution.workflow_id,),
            ).fetchone()

            if existing_attempt is not None:
                raise ValueError(
                    "Workflow execution cannot start with existing attempts."
                )

            connection.execute(
                """
                UPDATE workflow_executions
                SET status = ?, updated_at = ?, metadata_json = ?
                WHERE workflow_id = ?
                """,
                (
                    execution.status.value,
                    self._serialize_datetime(execution.updated_at),
                    metadata_json,
                    execution.workflow_id,
                ),
            )

            connection.execute(
                """
                INSERT INTO execution_attempts (
                    execution_id,
                    workflow_id,
                    attempt_number,
                    status,
                    started_at,
                    finished_at,
                    error
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    attempt.execution_id,
                    attempt.workflow_id,
                    attempt.attempt_number,
                    attempt.status.value,
                    self._serialize_datetime(attempt.started_at),
                    None,
                    None,
                ),
            )

    def save_attempt(self, attempt: ExecutionAttempt) -> None:
        """Insert a new immutable execution attempt."""
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO execution_attempts (
                    execution_id,
                    workflow_id,
                    attempt_number,
                    status,
                    started_at,
                    finished_at,
                    error
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    attempt.execution_id,
                    attempt.workflow_id,
                    attempt.attempt_number,
                    attempt.status.value,
                    self._serialize_datetime(attempt.started_at),
                    (
                        self._serialize_datetime(attempt.finished_at)
                        if attempt.finished_at is not None
                        else None
                    ),
                    attempt.error,
                ),
            )

    def finalize_execution(
        self,
        execution: WorkflowExecution,
        attempt: ExecutionAttempt,
    ) -> None:
        """Atomically finalize a workflow execution and its attempt."""
        if not isinstance(execution, WorkflowExecution):
            raise TypeError("Execution must be a WorkflowExecution.")

        if not isinstance(attempt, ExecutionAttempt):
            raise TypeError("Attempt must be an ExecutionAttempt.")

        supported_statuses = {
            WorkflowStatus.COMPLETED,
            WorkflowStatus.FAILED,
        }

        if execution.status not in supported_statuses:
            raise ValueError("Unsupported workflow finalization status.")

        if attempt.status not in supported_statuses:
            raise ValueError("Unsupported attempt finalization status.")

        if execution.status is not attempt.status:
            raise ValueError(
                "Workflow and attempt finalization statuses must match."
            )

        if attempt.finished_at is None:
            raise ValueError("Finalized attempt must have finished_at.")

        if execution.updated_at != attempt.finished_at:
            raise ValueError(
                "Workflow updated_at must match attempt finished_at."
            )

        metadata_json = self._serialize_metadata(execution.metadata)

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            persisted_execution = connection.execute(
                """
                SELECT status, created_at
                FROM workflow_executions
                WHERE workflow_id = ?
                """,
                (execution.workflow_id,),
            ).fetchone()

            if persisted_execution is None:
                raise ValueError("Workflow execution does not exist.")

            persisted_status = WorkflowStatus(persisted_execution[0])
            if persisted_status is not WorkflowStatus.IN_PROGRESS:
                raise ValueError(
                    "Workflow execution must be IN_PROGRESS before finalization."
                )

            WorkflowStatusTransitionPolicy().validate_transition(
                persisted_status,
                execution.status,
            )

            if (
                self._deserialize_datetime(persisted_execution[1])
                != execution.created_at
            ):
                raise ValueError(
                    "Workflow execution created_at cannot be changed."
                )

            persisted_attempt = connection.execute(
                """
                SELECT workflow_id, attempt_number, status, started_at
                FROM execution_attempts
                WHERE execution_id = ?
                """,
                (attempt.execution_id,),
            ).fetchone()

            if persisted_attempt is None:
                raise ValueError("Execution attempt does not exist.")

            if persisted_attempt[0] != attempt.workflow_id:
                raise ValueError("Attempt workflow_id cannot be changed.")

            if persisted_attempt[1] != attempt.attempt_number:
                raise ValueError("Attempt number cannot be changed.")

            if (
                self._deserialize_datetime(persisted_attempt[3])
                != attempt.started_at
            ):
                raise ValueError("Attempt started_at cannot be changed.")

            if persisted_attempt[2] != WorkflowStatus.IN_PROGRESS.value:
                raise ValueError(
                    "Execution attempt must be IN_PROGRESS before finalization."
                )

            if attempt.workflow_id != execution.workflow_id:
                raise ValueError(
                    "Workflow and attempt must belong to the same workflow."
                )

            connection.execute(
                """
                UPDATE workflow_executions
                SET status = ?, updated_at = ?, metadata_json = ?
                WHERE workflow_id = ?
                """,
                (
                    execution.status.value,
                    self._serialize_datetime(execution.updated_at),
                    metadata_json,
                    execution.workflow_id,
                ),
            )

            connection.execute(
                """
                UPDATE execution_attempts
                SET status = ?, finished_at = ?, error = ?
                WHERE execution_id = ?
                """,
                (
                    attempt.status.value,
                    self._serialize_datetime(attempt.finished_at),
                    attempt.error,
                    attempt.execution_id,
                ),
            )

    def get_attempt_by_id(
        self,
        execution_id: str,
    ) -> ExecutionAttempt | None:
        """Retrieve an execution attempt by its identity."""
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT execution_id, workflow_id, attempt_number,
                       status, started_at, finished_at, error
                FROM execution_attempts
                WHERE execution_id = ?
                """,
                (execution_id,),
            ).fetchone()

        if row is None:
            return None

        return self._attempt_from_row(row)

    def get_attempts(self, workflow_id: str) -> list[ExecutionAttempt]:
        """Return attempts belonging to a workflow execution."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT execution_id, workflow_id, attempt_number,
                       status, started_at, finished_at, error
                FROM execution_attempts
                WHERE workflow_id = ?
                ORDER BY attempt_number ASC
                """,
                (workflow_id,),
            ).fetchall()

        return [self._attempt_from_row(row) for row in rows]

    @classmethod
    def _stage_record_from_row(cls, row: tuple) -> StageExecutionRecord:
        """Reconstruct a stage execution record from a database row."""
        return StageExecutionRecord(
            execution_id=row[0],
            stage_name=row[1],
            stage_order=row[2],
            status=WorkflowStageStatus(row[3]),
            started_at=cls._deserialize_datetime(row[4]),
            finished_at=(
                cls._deserialize_datetime(row[5])
                if row[5] is not None
                else None
            ),
            error=row[6],
        )

    def save_stage_record(self, record: StageExecutionRecord) -> None:
        """Insert or transition a stage record without changing its identity."""
        allowed_transitions = {
            WorkflowStageStatus.PENDING: {
                WorkflowStageStatus.IN_PROGRESS,
                WorkflowStageStatus.SKIPPED,
            },
            WorkflowStageStatus.IN_PROGRESS: {
                WorkflowStageStatus.COMPLETED,
                WorkflowStageStatus.FAILED,
            },
        }

        with self._connect() as connection:
            existing = connection.execute(
                """
                SELECT stage_name, started_at, status, finished_at, error
                FROM stage_execution_records
                WHERE execution_id = ? AND stage_order = ?
                """,
                (record.execution_id, record.stage_order),
            ).fetchone()

            serialized_finished_at = (
                self._serialize_datetime(record.finished_at)
                if record.finished_at is not None
                else None
            )

            if existing is not None:
                if existing[0] != record.stage_name:
                    raise ValueError(
                        "Stage name cannot change for an existing stage order."
                    )

                persisted_started_at = self._deserialize_datetime(existing[1])
                if persisted_started_at != record.started_at:
                    raise ValueError(
                        "Stage started_at cannot change for an existing stage."
                    )

                persisted_status = WorkflowStageStatus(existing[2])
                persisted_finished_at = (
                    self._deserialize_datetime(existing[3])
                    if existing[3] is not None
                    else None
                )

                if (
                    persisted_status is record.status
                    and persisted_finished_at == record.finished_at
                    and existing[4] == record.error
                ):
                    return

                if record.status not in allowed_transitions.get(
                    persisted_status, set()
                ):
                    raise ValueError(
                        f"Invalid stage status transition: "
                        f"{persisted_status.value} -> {record.status.value}."
                    )

                connection.execute(
                    """
                    UPDATE stage_execution_records
                    SET status = ?, finished_at = ?, error = ?
                    WHERE execution_id = ? AND stage_order = ?
                    """,
                    (
                        record.status.value,
                        serialized_finished_at,
                        record.error,
                        record.execution_id,
                        record.stage_order,
                    ),
                )
                return

            if record.status not in {
                WorkflowStageStatus.PENDING,
                WorkflowStageStatus.IN_PROGRESS,
            }:
                raise ValueError(
                    "A new stage record must start as pending or in_progress."
                )

            connection.execute(
                """
                INSERT INTO stage_execution_records (
                    execution_id,
                    stage_name,
                    stage_order,
                    status,
                    started_at,
                    finished_at,
                    error
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.execution_id,
                    record.stage_name,
                    record.stage_order,
                    record.status.value,
                    self._serialize_datetime(record.started_at),
                    serialized_finished_at,
                    record.error,
                ),
            )

    def get_stage_records(
        self,
        execution_id: str,
    ) -> list[StageExecutionRecord]:
        """Return stage records belonging to an execution attempt."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT execution_id, stage_name, stage_order,
                       status, started_at, finished_at, error
                FROM stage_execution_records
                WHERE execution_id = ?
                ORDER BY stage_order ASC
                """,
                (execution_id,),
            ).fetchall()

        return [self._stage_record_from_row(row) for row in rows]

    @classmethod
    def _checkpoint_from_row(cls, row: tuple) -> WorkflowCheckpoint:
        """Reconstruct a workflow checkpoint from a database row."""
        return WorkflowCheckpoint(
            checkpoint_id=row[0],
            execution_id=row[1],
            stage_order=row[2],
            stage_name=row[3],
            checkpoint_sequence=row[4],
            schema_version=row[5],
            payload=json.loads(row[6]),
            created_at=cls._deserialize_datetime(row[7]),
        )

    def save_checkpoint(self, checkpoint: WorkflowCheckpoint) -> None:
        """Insert an immutable checkpoint for a completed stage."""
        if not isinstance(checkpoint, WorkflowCheckpoint):
            raise TypeError("Checkpoint must be a WorkflowCheckpoint.")

        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")

            attempt = connection.execute(
                """
                SELECT execution_id
                FROM execution_attempts
                WHERE execution_id = ?
                """,
                (checkpoint.execution_id,),
            ).fetchone()

            if attempt is None:
                raise ValueError(
                    "Checkpoint must reference an existing execution attempt."
                )

            stage = connection.execute(
                """
                SELECT stage_name, status
                FROM stage_execution_records
                WHERE execution_id = ? AND stage_order = ?
                """,
                (checkpoint.execution_id, checkpoint.stage_order),
            ).fetchone()

            if stage is None:
                raise ValueError(
                    "Checkpoint must reference an existing stage record."
                )

            if stage[0] != checkpoint.stage_name:
                raise ValueError(
                    "Checkpoint stage_name must match the persisted stage."
                )

            if stage[1] != WorkflowStageStatus.COMPLETED.value:
                raise ValueError(
                    "Checkpoint can only reference a completed stage."
                )

            connection.execute(
                """
                INSERT INTO workflow_checkpoints (
                    checkpoint_id,
                    execution_id,
                    stage_order,
                    stage_name,
                    checkpoint_sequence,
                    schema_version,
                    payload_json,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    checkpoint.checkpoint_id,
                    checkpoint.execution_id,
                    checkpoint.stage_order,
                    checkpoint.stage_name,
                    checkpoint.checkpoint_sequence,
                    checkpoint.schema_version,
                    checkpoint.payload_json,
                    self._serialize_datetime(checkpoint.created_at),
                ),
            )

    def get_checkpoint_by_id(
        self,
        checkpoint_id: str,
    ) -> WorkflowCheckpoint | None:
        """Retrieve a checkpoint by its identifier."""
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT checkpoint_id, execution_id, stage_order,
                       stage_name, checkpoint_sequence, schema_version,
                       payload_json, created_at
                FROM workflow_checkpoints
                WHERE checkpoint_id = ?
                """,
                (checkpoint_id,),
            ).fetchone()

        if row is None:
            return None

        return self._checkpoint_from_row(row)

    def get_checkpoints(
        self,
        execution_id: str,
    ) -> list[WorkflowCheckpoint]:
        """Return checkpoints ordered by sequence."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT checkpoint_id, execution_id, stage_order,
                       stage_name, checkpoint_sequence, schema_version,
                       payload_json, created_at
                FROM workflow_checkpoints
                WHERE execution_id = ?
                ORDER BY checkpoint_sequence ASC
                """,
                (execution_id,),
            ).fetchall()

        return [self._checkpoint_from_row(row) for row in rows]

    def get_latest_checkpoint(
        self,
        execution_id: str,
    ) -> WorkflowCheckpoint | None:
        """Retrieve the latest checkpoint for an execution attempt."""
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT checkpoint_id, execution_id, stage_order,
                       stage_name, checkpoint_sequence, schema_version,
                       payload_json, created_at
                FROM workflow_checkpoints
                WHERE execution_id = ?
                ORDER BY checkpoint_sequence DESC
                LIMIT 1
                """,
                (execution_id,),
            ).fetchone()

        if row is None:
            return None

        return self._checkpoint_from_row(row)
