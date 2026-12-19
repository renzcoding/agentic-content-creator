"""Test SQLite workflow execution repository."""

import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.workflows.sqlite_workflow_execution_repository import (
    SQLiteWorkflowExecutionRepository,
)
from app.workflows.workflow_execution import WorkflowExecution
from app.workflows.workflow_status import WorkflowStatus


class TestSQLiteWorkflowExecutionRepository(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "workflow.db"
        self.repository = SQLiteWorkflowExecutionRepository(
            str(self.database_path)
        )
        self.created_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.workflow_id = "12345678-1234-4234-8234-123456789abc"

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_execution(self, workflow_id=None, **kwargs):
        created_at = kwargs.pop("created_at", self.created_at)
        updated_at = kwargs.pop("updated_at", created_at)
        return WorkflowExecution(
            workflow_id=workflow_id or self.workflow_id,
            created_at=created_at,
            updated_at=updated_at,
            **kwargs,
        )

    def test_creates_database_file(self):
        self.assertTrue(self.database_path.exists())

    def test_creates_required_tables(self):
        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            rows = connection.execute(
                """
                SELECT name FROM sqlite_master WHERE type = 'table'
                """
            ).fetchall()

        table_names = {row[0] for row in rows}
        self.assertTrue({
            "workflow_executions",
            "execution_attempts",
            "stage_execution_records",
        }.issubset(table_names))

    def test_enables_foreign_keys_on_repository_connections(self):
        with self.repository._connect() as connection:
            result = connection.execute(
                "PRAGMA foreign_keys"
            ).fetchone()

        self.assertEqual(result[0], 1)

    def test_uses_independent_database_path(self):
        self.assertNotEqual(
            str(self.database_path),
            "outputs/conversations.db",
        )

    def test_saves_and_retrieves_execution(self):
        execution = self.create_execution(
            metadata={"source": "test", "settings": {"mode": "local"}}
        )

        self.repository.save(execution)
        result = self.repository.get_by_id(self.workflow_id)

        self.assertEqual(result.workflow_id, execution.workflow_id)
        self.assertEqual(result.status, execution.status)
        self.assertEqual(result.created_at, execution.created_at)
        self.assertEqual(result.updated_at, execution.updated_at)
        self.assertEqual(result.metadata, execution.metadata)

    def test_returns_none_for_missing_execution(self):
        self.assertIsNone(
            self.repository.get_by_id(self.workflow_id)
        )

    def test_updates_execution_without_changing_created_at(self):
        execution = self.create_execution()
        self.repository.save(execution)

        execution.status = WorkflowStatus.IN_PROGRESS
        execution.updated_at = self.created_at + timedelta(minutes=1)
        execution.metadata["progress"] = "started"

        self.repository.save(execution)
        result = self.repository.get_by_id(self.workflow_id)

        self.assertEqual(result.status, WorkflowStatus.IN_PROGRESS)
        self.assertEqual(result.created_at, self.created_at)
        self.assertEqual(result.updated_at, execution.updated_at)
        self.assertEqual(result.metadata["progress"], "started")

    def test_rejects_changed_created_at(self):
        self.repository.save(self.create_execution())

        changed_execution = self.create_execution(
            created_at=self.created_at + timedelta(seconds=1)
        )

        with self.assertRaises(ValueError):
            self.repository.save(changed_execution)

    def test_rejects_non_json_metadata(self):
        execution = self.create_execution(
            metadata={"unsupported": object()}
        )

        with self.assertRaises(ValueError):
            self.repository.save(execution)

        self.assertIsNone(
            self.repository.get_by_id(self.workflow_id)
        )

    def test_lists_executions_in_deterministic_order(self):
        second_id = "22345678-1234-4234-8234-123456789abc"
        first = self.create_execution(workflow_id=self.workflow_id)
        second = self.create_execution(workflow_id=second_id)

        self.repository.save(second)
        self.repository.save(first)

        results = self.repository.list_all()

        self.assertEqual(
            [item.workflow_id for item in results],
            sorted([self.workflow_id, second_id]),
        )


    def create_attempt(
        self,
        attempt_number=1,
        execution_id="32345678-1234-4234-8234-123456789abc",
        workflow_id=None,
        status=WorkflowStatus.IN_PROGRESS,
        **kwargs,
    ):
        from app.workflows.execution_attempt import ExecutionAttempt

        return ExecutionAttempt(
            execution_id=execution_id,
            workflow_id=workflow_id or self.workflow_id,
            attempt_number=attempt_number,
            status=status,
            started_at=self.created_at,
            **kwargs,
        )

    def test_saves_and_retrieves_execution_attempt(self):
        from app.workflows.execution_attempt import ExecutionAttempt

        self.repository.save(self.create_execution())
        attempt = self.create_attempt()

        self.repository.save_attempt(attempt)
        result = self.repository.get_attempt_by_id(attempt.execution_id)

        self.assertIsInstance(result, ExecutionAttempt)
        self.assertEqual(result.execution_id, attempt.execution_id)
        self.assertEqual(result.workflow_id, self.workflow_id)
        self.assertEqual(result.attempt_number, 1)
        self.assertEqual(result.status, WorkflowStatus.IN_PROGRESS)
        self.assertEqual(result.started_at, self.created_at)

    def test_starts_workflow_and_initial_attempt_atomically(self):
        self.repository.save(self.create_execution())

        started_execution = self.create_execution(
            status=WorkflowStatus.IN_PROGRESS,
        )
        attempt = self.create_attempt()

        self.repository.start_execution_attempt(
            started_execution,
            attempt,
        )

        persisted_execution = self.repository.get_by_id(self.workflow_id)
        persisted_attempt = self.repository.get_attempt_by_id(
            attempt.execution_id
        )

        self.assertEqual(
            persisted_execution.status,
            WorkflowStatus.IN_PROGRESS,
        )
        self.assertEqual(
            persisted_execution.updated_at,
            attempt.started_at,
        )
        self.assertEqual(persisted_attempt.execution_id, attempt.execution_id)
        self.assertEqual(persisted_attempt.attempt_number, 1)
        self.assertEqual(
            persisted_attempt.status,
            WorkflowStatus.IN_PROGRESS,
        )
        self.assertEqual(
            self.repository.get_attempts(self.workflow_id),
            [attempt],
        )

    def test_rejects_start_when_workflow_has_existing_attempt(self):
        self.repository.save(self.create_execution())
        existing_attempt = self.create_attempt()
        self.repository.save_attempt(existing_attempt)

        with self.assertRaises(ValueError):
            self.repository.start_execution_attempt(
                self.create_execution(status=WorkflowStatus.IN_PROGRESS),
                self.create_attempt(
                    execution_id="42345678-1234-4234-8234-123456789abc"
                ),
            )

        persisted_execution = self.repository.get_by_id(self.workflow_id)

        self.assertEqual(
            persisted_execution.status,
            WorkflowStatus.PENDING,
        )
        self.assertEqual(
            self.repository.get_attempts(self.workflow_id),
            [existing_attempt],
        )

    def test_rejects_concurrent_starts_for_the_same_workflow(self):
        self.repository.save(self.create_execution())

        barrier = threading.Barrier(2)
        outcomes = []

        def start_attempt(execution_id):
            execution = self.create_execution(
                status=WorkflowStatus.IN_PROGRESS,
            )
            attempt = self.create_attempt(execution_id=execution_id)

            try:
                barrier.wait(timeout=5)
                self.repository.start_execution_attempt(
                    execution,
                    attempt,
                )
                outcomes.append(("success", None))
            except Exception as error:
                outcomes.append(("error", error))

        execution_ids = [
            "62345678-1234-4234-8234-123456789abc",
            "72345678-1234-4234-8234-123456789abc",
        ]
        threads = [
            threading.Thread(target=start_attempt, args=(execution_id,))
            for execution_id in execution_ids
        ]

        for thread in threads:
            thread.start()

        for thread in threads:
            thread.join(timeout=10)

        self.assertTrue(
            all(not thread.is_alive() for thread in threads),
            "Concurrent start threads did not finish.",
        )

        successes = [item for item in outcomes if item[0] == "success"]
        errors = [item[1] for item in outcomes if item[0] == "error"]

        self.assertEqual(len(outcomes), 2)
        self.assertEqual(len(successes), 1)
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], ValueError)

        persisted_execution = self.repository.get_by_id(self.workflow_id)
        persisted_attempts = self.repository.get_attempts(self.workflow_id)

        self.assertEqual(
            persisted_execution.status,
            WorkflowStatus.IN_PROGRESS,
        )
        self.assertEqual(len(persisted_attempts), 1)
        self.assertEqual(persisted_attempts[0].attempt_number, 1)

    def test_rolls_back_workflow_start_when_attempt_insert_fails(self):
        self.repository.save(self.create_execution())

        with closing(sqlite3.connect(self.database_path)) as connection, connection:
            connection.execute(
                """
                CREATE TRIGGER reject_initial_attempt
                BEFORE INSERT ON execution_attempts
                BEGIN
                    SELECT RAISE(ABORT, 'Initial attempt rejected.');
                END
                """
            )

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.start_execution_attempt(
                self.create_execution(status=WorkflowStatus.IN_PROGRESS),
                self.create_attempt(),
            )

        persisted_execution = self.repository.get_by_id(self.workflow_id)

        self.assertEqual(
            persisted_execution.status,
            WorkflowStatus.PENDING,
        )
        self.assertEqual(
            self.repository.get_attempts(self.workflow_id),
            [],
        )

    def test_returns_none_for_missing_attempt(self):
        self.assertIsNone(
            self.repository.get_attempt_by_id(
                "42345678-1234-4234-8234-123456789abc"
            )
        )

    def test_rejects_attempt_for_missing_workflow(self):
        attempt = self.create_attempt(
            workflow_id="52345678-1234-4234-8234-123456789abc"
        )

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.save_attempt(attempt)

    def test_rejects_duplicate_attempt_execution_id(self):
        self.repository.save(self.create_execution())
        attempt = self.create_attempt()
        self.repository.save_attempt(attempt)

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.save_attempt(attempt)

    def test_rejects_duplicate_attempt_number_for_workflow(self):
        self.repository.save(self.create_execution())
        self.repository.save_attempt(self.create_attempt())

        duplicate = self.create_attempt(
            execution_id="62345678-1234-4234-8234-123456789abc"
        )

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.save_attempt(duplicate)

    def test_allows_same_attempt_number_for_different_workflows(self):
        second_workflow_id = "22345678-1234-4234-8234-123456789abc"
        self.repository.save(self.create_execution())
        self.repository.save(
            self.create_execution(workflow_id=second_workflow_id)
        )

        self.repository.save_attempt(self.create_attempt())
        second_attempt = self.create_attempt(
            execution_id="62345678-1234-4234-8234-123456789abc",
            workflow_id=second_workflow_id,
        )
        self.repository.save_attempt(second_attempt)

        self.assertEqual(
            self.repository.get_attempt_by_id(
                second_attempt.execution_id
            ).workflow_id,
            second_workflow_id,
        )

    def test_lists_attempts_by_attempt_number(self):
        self.repository.save(self.create_execution())

        second = self.create_attempt(
            attempt_number=2,
            execution_id="62345678-1234-4234-8234-123456789abc",
        )
        first = self.create_attempt()

        self.repository.save_attempt(second)
        self.repository.save_attempt(first)

        results = self.repository.get_attempts(self.workflow_id)

        self.assertEqual(
            [item.attempt_number for item in results],
            [1, 2],
        )

    def test_returns_empty_attempt_list_for_unknown_workflow(self):
        self.assertEqual(
            self.repository.get_attempts(self.workflow_id),
            [],
        )

    def test_persists_failed_attempt_error_and_finished_at(self):
        from app.workflows.execution_attempt import ExecutionAttempt

        self.repository.save(self.create_execution())
        finished_at = self.created_at + timedelta(minutes=2)
        attempt = self.create_attempt(
            status=WorkflowStatus.FAILED,
            finished_at=finished_at,
            error="Stage execution failed.",
        )

        self.repository.save_attempt(attempt)
        result = self.repository.get_attempt_by_id(attempt.execution_id)

        self.assertEqual(result.status, WorkflowStatus.FAILED)
        self.assertEqual(result.finished_at, finished_at)
        self.assertEqual(result.error, "Stage execution failed.")


    def create_stage_record(
        self,
        execution_id="32345678-1234-4234-8234-123456789abc",
        stage_name="research",
        stage_order=1,
        status=None,
        **kwargs,
    ):
        from app.workflows.stage_execution_record import StageExecutionRecord
        from app.workflows.workflow_stage_status import WorkflowStageStatus

        return StageExecutionRecord(
            execution_id=execution_id,
            stage_name=stage_name,
            stage_order=stage_order,
            status=status or WorkflowStageStatus.IN_PROGRESS,
            started_at=self.created_at,
            **kwargs,
        )

    def prepare_attempt(self):
        self.repository.save(self.create_execution())
        self.repository.save_attempt(self.create_attempt())

    def test_saves_and_retrieves_stage_record(self):
        from app.workflows.stage_execution_record import StageExecutionRecord

        self.prepare_attempt()
        record = self.create_stage_record()

        self.repository.save_stage_record(record)
        results = self.repository.get_stage_records(
            record.execution_id
        )

        self.assertEqual(len(results), 1)
        self.assertIsInstance(results[0], StageExecutionRecord)
        self.assertEqual(results[0].execution_id, record.execution_id)
        self.assertEqual(results[0].stage_name, "research")
        self.assertEqual(results[0].stage_order, 1)
        self.assertEqual(results[0].status.value, "in_progress")
        self.assertEqual(results[0].started_at, self.created_at)

    def test_returns_empty_stage_records_for_unknown_attempt(self):
        self.assertEqual(
            self.repository.get_stage_records(
                "42345678-1234-4234-8234-123456789abc"
            ),
            [],
        )

    def test_rejects_stage_record_for_missing_attempt(self):
        record = self.create_stage_record(
            execution_id="42345678-1234-4234-8234-123456789abc"
        )

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.save_stage_record(record)

    def test_updates_stage_record_status_without_changing_identity(self):
        from app.workflows.workflow_stage_status import WorkflowStageStatus

        self.prepare_attempt()
        record = self.create_stage_record()
        self.repository.save_stage_record(record)

        completed = self.create_stage_record(
            status=WorkflowStageStatus.COMPLETED,
            finished_at=self.created_at + timedelta(minutes=1),
        )
        self.repository.save_stage_record(completed)

        results = self.repository.get_stage_records(record.execution_id)

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].stage_name, "research")
        self.assertEqual(results[0].stage_order, 1)
        self.assertEqual(results[0].status, WorkflowStageStatus.COMPLETED)
        self.assertEqual(
            results[0].finished_at,
            completed.finished_at,
        )

    def test_accepts_identical_stage_record_idempotently(self):
        self.prepare_attempt()
        record = self.create_stage_record()

        self.repository.save_stage_record(record)
        self.repository.save_stage_record(record)

        self.assertEqual(
            self.repository.get_stage_records(record.execution_id),
            [record],
        )

    def test_rejects_direct_pending_to_completed_transition(self):
        from app.workflows.workflow_stage_status import WorkflowStageStatus

        self.prepare_attempt()
        pending = self.create_stage_record(
            status=WorkflowStageStatus.PENDING
        )
        self.repository.save_stage_record(pending)

        completed = self.create_stage_record(
            status=WorkflowStageStatus.COMPLETED,
            finished_at=self.created_at + timedelta(minutes=1),
        )

        with self.assertRaisesRegex(ValueError, "Invalid stage status transition"):
            self.repository.save_stage_record(completed)

        self.assertEqual(
            self.repository.get_stage_records(pending.execution_id),
            [pending],
        )

    def test_rejects_terminal_stage_status_rewrite(self):
        from app.workflows.workflow_stage_status import WorkflowStageStatus

        self.prepare_attempt()
        initial = self.create_stage_record()
        self.repository.save_stage_record(initial)

        completed = self.create_stage_record(
            status=WorkflowStageStatus.COMPLETED,
            finished_at=self.created_at + timedelta(minutes=1),
        )
        self.repository.save_stage_record(completed)

        failed = self.create_stage_record(
            status=WorkflowStageStatus.FAILED,
            finished_at=self.created_at + timedelta(minutes=2),
            error="Unexpected failure.",
        )

        with self.assertRaisesRegex(ValueError, "Invalid stage status transition"):
            self.repository.save_stage_record(failed)

        self.assertEqual(
            self.repository.get_stage_records(initial.execution_id),
            [completed],
        )

    def test_rejects_terminal_status_on_initial_insert(self):
        from app.workflows.workflow_stage_status import WorkflowStageStatus

        self.prepare_attempt()
        completed = self.create_stage_record(
            status=WorkflowStageStatus.COMPLETED,
            finished_at=self.created_at + timedelta(minutes=1),
        )

        with self.assertRaisesRegex(ValueError, "must start"):
            self.repository.save_stage_record(completed)

    def test_allows_pending_to_skipped_transition(self):
        from app.workflows.workflow_stage_status import WorkflowStageStatus

        self.prepare_attempt()
        pending = self.create_stage_record(
            status=WorkflowStageStatus.PENDING
        )
        self.repository.save_stage_record(pending)

        skipped = self.create_stage_record(
            status=WorkflowStageStatus.SKIPPED,
            finished_at=self.created_at + timedelta(minutes=1),
        )
        self.repository.save_stage_record(skipped)

        self.assertEqual(
            self.repository.get_stage_records(pending.execution_id),
            [skipped],
        )

    def test_rejects_changed_stage_started_at(self):
        from app.workflows.stage_execution_record import StageExecutionRecord
        from app.workflows.workflow_stage_status import WorkflowStageStatus

        self.prepare_attempt()
        initial_record = self.create_stage_record()
        self.repository.save_stage_record(initial_record)

        conflicting = StageExecutionRecord(
            execution_id=initial_record.execution_id,
            stage_name=initial_record.stage_name,
            stage_order=initial_record.stage_order,
            status=WorkflowStageStatus.COMPLETED,
            started_at=self.created_at + timedelta(seconds=30),
            finished_at=self.created_at + timedelta(minutes=1),
        )

        with self.assertRaises(ValueError):
            self.repository.save_stage_record(conflicting)

        stored = self.repository.get_stage_records(
            initial_record.execution_id
        )[0]
        self.assertEqual(stored.status, WorkflowStageStatus.IN_PROGRESS)
        self.assertEqual(stored.started_at, initial_record.started_at)

    def test_rejects_stage_name_change_for_existing_stage_order(self):
        self.prepare_attempt()
        self.repository.save_stage_record(self.create_stage_record())

        conflicting = self.create_stage_record(
            stage_name="content_generation"
        )

        with self.assertRaises(ValueError):
            self.repository.save_stage_record(conflicting)

    def test_rejects_stage_order_change_for_existing_stage_name(self):
        self.prepare_attempt()
        self.repository.save_stage_record(self.create_stage_record())

        conflicting = self.create_stage_record(stage_order=2)

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.save_stage_record(conflicting)

    def test_rejects_duplicate_stage_name_at_different_order(self):
        self.prepare_attempt()
        self.repository.save_stage_record(self.create_stage_record())

        duplicate = self.create_stage_record(stage_order=2)

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.save_stage_record(duplicate)

    def test_lists_stage_records_by_stage_order(self):
        self.prepare_attempt()
        second = self.create_stage_record(
            stage_name="generation",
            stage_order=2,
        )
        first = self.create_stage_record()

        self.repository.save_stage_record(second)
        self.repository.save_stage_record(first)

        results = self.repository.get_stage_records(
            first.execution_id
        )

        self.assertEqual(
            [record.stage_order for record in results],
            [1, 2],
        )

    def test_persists_failed_stage_error_and_finished_at(self):
        from app.workflows.workflow_stage_status import WorkflowStageStatus

        self.prepare_attempt()
        initial = self.create_stage_record()
        self.repository.save_stage_record(initial)

        finished_at = self.created_at + timedelta(minutes=2)
        record = self.create_stage_record(
            status=WorkflowStageStatus.FAILED,
            finished_at=finished_at,
            error="Research stage failed.",
        )

        self.repository.save_stage_record(record)
        result = self.repository.get_stage_records(record.execution_id)[0]

        self.assertEqual(result.status, WorkflowStageStatus.FAILED)
        self.assertEqual(result.finished_at, finished_at)
        self.assertEqual(result.error, "Research stage failed.")


    def create_checkpoint(
        self,
        execution_id="32345678-1234-4234-8234-123456789abc",
        stage_order=1,
        stage_name="research",
        checkpoint_sequence=1,
        checkpoint_id="52345678-1234-4234-8234-123456789abc",
        payload=None,
    ):
        from app.workflows.workflow_checkpoint import WorkflowCheckpoint

        return WorkflowCheckpoint(
            checkpoint_id=checkpoint_id,
            execution_id=execution_id,
            stage_order=stage_order,
            stage_name=stage_name,
            checkpoint_sequence=checkpoint_sequence,
            schema_version=1,
            payload=payload or {"result": "completed"},
            created_at=self.created_at,
        )

    def prepare_completed_stage(self):
        from app.workflows.workflow_stage_status import WorkflowStageStatus

        self.prepare_attempt()
        initial = self.create_stage_record()
        self.repository.save_stage_record(initial)

        record = self.create_stage_record(
            status=WorkflowStageStatus.COMPLETED,
            finished_at=self.created_at + timedelta(minutes=1),
        )
        self.repository.save_stage_record(record)
        return record

    def test_saves_and_retrieves_checkpoint(self):
        self.prepare_completed_stage()
        checkpoint = self.create_checkpoint(
            payload={"items": [1, 2], "result": "completed"}
        )

        self.repository.save_checkpoint(checkpoint)

        stored = self.repository.get_checkpoint_by_id(
            checkpoint.checkpoint_id
        )
        self.assertEqual(stored, checkpoint)
        self.assertEqual(stored.payload, checkpoint.payload)

    def test_returns_checkpoints_ordered_by_sequence(self):
        self.prepare_completed_stage()
        second = self.create_checkpoint(
            checkpoint_sequence=2,
            checkpoint_id="62345678-1234-4234-8234-123456789abc",
        )
        first = self.create_checkpoint()

        self.repository.save_checkpoint(second)
        self.repository.save_checkpoint(first)

        results = self.repository.get_checkpoints(first.execution_id)
        self.assertEqual(
            [item.checkpoint_sequence for item in results],
            [1, 2],
        )

    def test_returns_latest_checkpoint(self):
        self.prepare_completed_stage()
        first = self.create_checkpoint()
        latest = self.create_checkpoint(
            checkpoint_sequence=2,
            checkpoint_id="62345678-1234-4234-8234-123456789abc",
        )

        self.repository.save_checkpoint(first)
        self.repository.save_checkpoint(latest)

        self.assertEqual(
            self.repository.get_latest_checkpoint(first.execution_id),
            latest,
        )

    def test_returns_empty_results_for_unknown_checkpoint_scope(self):
        unknown_id = "72345678-1234-4234-8234-123456789abc"

        self.assertIsNone(self.repository.get_checkpoint_by_id(unknown_id))
        self.assertEqual(self.repository.get_checkpoints(unknown_id), [])
        self.assertIsNone(self.repository.get_latest_checkpoint(unknown_id))

    def test_rejects_checkpoint_for_missing_attempt(self):
        checkpoint = self.create_checkpoint(
            execution_id="42345678-1234-4234-8234-123456789abc"
        )

        with self.assertRaisesRegex(ValueError, "existing execution attempt"):
            self.repository.save_checkpoint(checkpoint)

    def test_rejects_checkpoint_for_missing_stage(self):
        self.prepare_attempt()
        checkpoint = self.create_checkpoint(stage_order=2)

        with self.assertRaisesRegex(ValueError, "existing stage record"):
            self.repository.save_checkpoint(checkpoint)

    def test_rejects_checkpoint_with_mismatched_stage_name(self):
        self.prepare_completed_stage()
        checkpoint = self.create_checkpoint(stage_name="generation")

        with self.assertRaisesRegex(ValueError, "stage_name"):
            self.repository.save_checkpoint(checkpoint)

    def test_rejects_checkpoint_for_incomplete_stage(self):
        self.prepare_attempt()
        self.repository.save_stage_record(self.create_stage_record())
        checkpoint = self.create_checkpoint()

        with self.assertRaisesRegex(ValueError, "completed stage"):
            self.repository.save_checkpoint(checkpoint)

    def test_rejects_concurrent_duplicate_checkpoint_sequence(self):
        self.prepare_completed_stage()

        checkpoints = [
            self.create_checkpoint(),
            self.create_checkpoint(
                checkpoint_id="62345678-1234-4234-8234-123456789abc",
            ),
        ]
        barrier = threading.Barrier(2)
        outcomes = []

        def save_checkpoint(checkpoint):
            try:
                barrier.wait(timeout=5)
                self.repository.save_checkpoint(checkpoint)
                outcomes.append(("success", None))
            except Exception as error:
                outcomes.append(("error", error))

        threads = [
            threading.Thread(target=save_checkpoint, args=(checkpoint,))
            for checkpoint in checkpoints
        ]

        for thread in threads:
            thread.start()

        for thread in threads:
            thread.join(timeout=10)

        self.assertTrue(
            all(not thread.is_alive() for thread in threads),
            "Concurrent checkpoint threads did not finish.",
        )

        successes = [item for item in outcomes if item[0] == "success"]
        errors = [item[1] for item in outcomes if item[0] == "error"]

        self.assertEqual(len(outcomes), 2)
        self.assertEqual(len(successes), 1)
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], sqlite3.IntegrityError)

        stored = self.repository.get_checkpoints(
            checkpoints[0].execution_id
        )
        self.assertEqual(len(stored), 1)
        self.assertEqual(stored[0].checkpoint_sequence, 1)

    def test_rejects_duplicate_checkpoint_id(self):
        self.prepare_completed_stage()
        first = self.create_checkpoint()
        duplicate = self.create_checkpoint(
            checkpoint_sequence=2,
        )

        self.repository.save_checkpoint(first)

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.save_checkpoint(duplicate)

        self.assertEqual(
            len(self.repository.get_checkpoints(first.execution_id)),
            1,
        )

    def test_rejects_duplicate_checkpoint_sequence(self):
        self.prepare_completed_stage()
        first = self.create_checkpoint()
        duplicate = self.create_checkpoint(
            checkpoint_id="62345678-1234-4234-8234-123456789abc"
        )

        self.repository.save_checkpoint(first)

        with self.assertRaises(sqlite3.IntegrityError):
            self.repository.save_checkpoint(duplicate)

        self.assertEqual(
            len(self.repository.get_checkpoints(first.execution_id)),
            1,
        )

    def test_finalizes_workflow_and_attempt_atomically(self):
        self.repository.save(
            self.create_execution(status=WorkflowStatus.IN_PROGRESS)
        )
        initial_attempt = self.create_attempt()
        self.repository.save_attempt(initial_attempt)

        finished_at = self.created_at + timedelta(minutes=2)
        finalized_execution = self.create_execution(
            status=WorkflowStatus.COMPLETED,
            updated_at=finished_at,
        )

        from app.workflows.execution_attempt import ExecutionAttempt

        finalized_attempt = ExecutionAttempt(
            execution_id=initial_attempt.execution_id,
            workflow_id=initial_attempt.workflow_id,
            attempt_number=initial_attempt.attempt_number,
            status=WorkflowStatus.COMPLETED,
            started_at=initial_attempt.started_at,
            finished_at=finished_at,
        )

        self.repository.finalize_execution(
            finalized_execution,
            finalized_attempt,
        )

        stored_execution = self.repository.get_by_id(self.workflow_id)
        stored_attempt = self.repository.get_attempt_by_id(
            initial_attempt.execution_id
        )

        self.assertEqual(stored_execution.status, WorkflowStatus.COMPLETED)
        self.assertEqual(stored_execution.updated_at, finished_at)
        self.assertEqual(stored_attempt.status, WorkflowStatus.COMPLETED)
        self.assertEqual(stored_attempt.finished_at, finished_at)
        self.assertEqual(
            stored_attempt.execution_id,
            initial_attempt.execution_id,
        )

    def test_rolls_back_workflow_finalization_when_attempt_update_fails(self):
        self.repository.save(
            self.create_execution(status=WorkflowStatus.IN_PROGRESS)
        )
        initial_attempt = self.create_attempt()
        self.repository.save_attempt(initial_attempt)

        finished_at = self.created_at + timedelta(minutes=2)
        finalized_execution = self.create_execution(
            status=WorkflowStatus.COMPLETED,
            updated_at=finished_at,
        )

        from app.workflows.execution_attempt import ExecutionAttempt

        finalized_attempt = ExecutionAttempt(
            execution_id=initial_attempt.execution_id,
            workflow_id=initial_attempt.workflow_id,
            attempt_number=initial_attempt.attempt_number,
            status=WorkflowStatus.COMPLETED,
            started_at=initial_attempt.started_at,
            finished_at=finished_at,
        )

        with self.repository._connect() as connection:
            connection.execute(
                """
                CREATE TRIGGER reject_attempt_finalization
                BEFORE UPDATE ON execution_attempts
                BEGIN
                    SELECT RAISE(ABORT, 'forced attempt update failure');
                END;
                """
            )

        with self.assertRaises(sqlite3.DatabaseError):
            self.repository.finalize_execution(
                finalized_execution,
                finalized_attempt,
            )

        stored_execution = self.repository.get_by_id(self.workflow_id)
        stored_attempt = self.repository.get_attempt_by_id(
            initial_attempt.execution_id
        )

        self.assertEqual(
            stored_execution.status,
            WorkflowStatus.IN_PROGRESS,
        )
        self.assertEqual(
            stored_attempt.status,
            WorkflowStatus.IN_PROGRESS,
        )
        self.assertIsNone(stored_attempt.finished_at)


    def test_rejects_unsupported_workflow_finalization_status(self):
        self.repository.save(
            self.create_execution(status=WorkflowStatus.IN_PROGRESS)
        )
        initial_attempt = self.create_attempt()
        self.repository.save_attempt(initial_attempt)

        finished_at = self.created_at + timedelta(minutes=2)
        finalized_execution = self.create_execution(
            status=WorkflowStatus.CANCELLED,
            updated_at=finished_at,
        )

        from app.workflows.execution_attempt import ExecutionAttempt

        finalized_attempt = ExecutionAttempt(
            execution_id=initial_attempt.execution_id,
            workflow_id=initial_attempt.workflow_id,
            attempt_number=initial_attempt.attempt_number,
            status=WorkflowStatus.CANCELLED,
            started_at=initial_attempt.started_at,
            finished_at=finished_at,
        )

        with self.assertRaises(ValueError):
            self.repository.finalize_execution(
                finalized_execution,
                finalized_attempt,
            )

        stored_execution = self.repository.get_by_id(self.workflow_id)
        stored_attempt = self.repository.get_attempt_by_id(
            initial_attempt.execution_id
        )

        self.assertEqual(stored_execution.status, WorkflowStatus.IN_PROGRESS)
        self.assertEqual(stored_attempt.status, WorkflowStatus.IN_PROGRESS)

    def test_rejects_mismatched_workflow_and_attempt_statuses(self):
        self.repository.save(
            self.create_execution(status=WorkflowStatus.IN_PROGRESS)
        )
        initial_attempt = self.create_attempt()
        self.repository.save_attempt(initial_attempt)

        finished_at = self.created_at + timedelta(minutes=2)
        finalized_execution = self.create_execution(
            status=WorkflowStatus.COMPLETED,
            updated_at=finished_at,
        )

        from app.workflows.execution_attempt import ExecutionAttempt

        finalized_attempt = ExecutionAttempt(
            execution_id=initial_attempt.execution_id,
            workflow_id=initial_attempt.workflow_id,
            attempt_number=initial_attempt.attempt_number,
            status=WorkflowStatus.FAILED,
            started_at=initial_attempt.started_at,
            finished_at=finished_at,
            error="Execution failed.",
        )

        with self.assertRaises(ValueError):
            self.repository.finalize_execution(
                finalized_execution,
                finalized_attempt,
            )

        stored_execution = self.repository.get_by_id(self.workflow_id)
        stored_attempt = self.repository.get_attempt_by_id(
            initial_attempt.execution_id
        )

        self.assertEqual(stored_execution.status, WorkflowStatus.IN_PROGRESS)
        self.assertEqual(stored_attempt.status, WorkflowStatus.IN_PROGRESS)


    def test_rejects_mismatched_finalization_timestamps(self):
        from app.workflows.execution_attempt import ExecutionAttempt

        self.repository.save(
            self.create_execution(status=WorkflowStatus.IN_PROGRESS)
        )
        initial_attempt = self.create_attempt()
        self.repository.save_attempt(initial_attempt)

        finished_at = self.created_at + timedelta(minutes=2)
        finalized_execution = self.create_execution(
            status=WorkflowStatus.COMPLETED,
            updated_at=finished_at + timedelta(seconds=1),
        )
        finalized_attempt = ExecutionAttempt(
            execution_id=initial_attempt.execution_id,
            workflow_id=initial_attempt.workflow_id,
            attempt_number=initial_attempt.attempt_number,
            status=WorkflowStatus.COMPLETED,
            started_at=initial_attempt.started_at,
            finished_at=finished_at,
        )

        with self.assertRaises(ValueError):
            self.repository.finalize_execution(
                finalized_execution,
                finalized_attempt,
            )

        stored_execution = self.repository.get_by_id(self.workflow_id)
        stored_attempt = self.repository.get_attempt_by_id(
            initial_attempt.execution_id
        )
        self.assertEqual(stored_execution.status, WorkflowStatus.IN_PROGRESS)
        self.assertEqual(stored_attempt.status, WorkflowStatus.IN_PROGRESS)

    def test_rejects_finalization_for_missing_workflow(self):
        from app.workflows.execution_attempt import ExecutionAttempt

        initial_attempt = self.create_attempt()
        finished_at = self.created_at + timedelta(minutes=2)

        finalized_execution = self.create_execution(
            workflow_id="42345678-1234-4234-8234-123456789abc",
            status=WorkflowStatus.COMPLETED,
            updated_at=finished_at,
        )
        finalized_attempt = ExecutionAttempt(
            execution_id=initial_attempt.execution_id,
            workflow_id=finalized_execution.workflow_id,
            attempt_number=initial_attempt.attempt_number,
            status=WorkflowStatus.COMPLETED,
            started_at=initial_attempt.started_at,
            finished_at=finished_at,
        )

        with self.assertRaises(ValueError):
            self.repository.finalize_execution(
                finalized_execution,
                finalized_attempt,
            )

    def test_rejects_finalization_for_missing_attempt(self):
        self.repository.save(
            self.create_execution(status=WorkflowStatus.IN_PROGRESS)
        )

        from app.workflows.execution_attempt import ExecutionAttempt

        finished_at = self.created_at + timedelta(minutes=2)
        finalized_attempt = ExecutionAttempt(
            execution_id="42345678-1234-4234-8234-123456789abc",
            workflow_id=self.workflow_id,
            attempt_number=1,
            status=WorkflowStatus.COMPLETED,
            started_at=self.created_at,
            finished_at=finished_at,
        )
        finalized_execution = self.create_execution(
            status=WorkflowStatus.COMPLETED,
            updated_at=finished_at,
        )

        with self.assertRaises(ValueError):
            self.repository.finalize_execution(
                finalized_execution,
                finalized_attempt,
            )

        stored_execution = self.repository.get_by_id(self.workflow_id)
        self.assertEqual(stored_execution.status, WorkflowStatus.IN_PROGRESS)

    def test_rejects_changed_attempt_started_at(self):
        self.repository.save(
            self.create_execution(status=WorkflowStatus.IN_PROGRESS)
        )
        initial_attempt = self.create_attempt()
        self.repository.save_attempt(initial_attempt)

        from app.workflows.execution_attempt import ExecutionAttempt

        finished_at = self.created_at + timedelta(minutes=2)
        finalized_attempt = ExecutionAttempt(
            execution_id=initial_attempt.execution_id,
            workflow_id=initial_attempt.workflow_id,
            attempt_number=initial_attempt.attempt_number,
            status=WorkflowStatus.COMPLETED,
            started_at=self.created_at + timedelta(seconds=30),
            finished_at=finished_at,
        )
        finalized_execution = self.create_execution(
            status=WorkflowStatus.COMPLETED,
            updated_at=finished_at,
        )

        with self.assertRaises(ValueError):
            self.repository.finalize_execution(
                finalized_execution,
                finalized_attempt,
            )

        stored_attempt = self.repository.get_attempt_by_id(
            initial_attempt.execution_id
        )
        self.assertEqual(stored_attempt.status, WorkflowStatus.IN_PROGRESS)
        self.assertEqual(stored_attempt.started_at, initial_attempt.started_at)


if __name__ == "__main__":
    unittest.main()
