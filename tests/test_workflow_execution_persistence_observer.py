"""Test workflow execution persistence observer lifecycle behavior."""

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from app.application.workflow_execution_persistence_observer import (
    WorkflowExecutionPersistenceObserver,
)
from app.workflows.sqlite_workflow_execution_repository import (
    SQLiteWorkflowExecutionRepository,
)
from app.workflows.workflow_context import WorkflowContext
from app.workflows.workflow_status import WorkflowStatus
from app.workflows.workflow_stage_status import WorkflowStageStatus


class TestWorkflowExecutionPersistenceObserver(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_path = Path(self.temp_dir.name) / "workflow.db"
        self.repository = SQLiteWorkflowExecutionRepository(
            str(database_path)
        )
        self.context = WorkflowContext()
        self.observer = WorkflowExecutionPersistenceObserver(
            self.context,
            self.repository,
        )
        self.created_at = datetime.now(timezone.utc)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _start_observer_stage(self, stage_name="planning", stage_order=1):
        self.observer.on_workflow_created(
            self.context.workflow_id,
            self.created_at,
        )
        self.observer.on_workflow_started(
            self.context.workflow_id,
            datetime.now(timezone.utc),
        )
        self.observer.on_stage_started(
            stage_name,
            stage_order,
            datetime.now(timezone.utc),
        )

    def test_completed_stage_persists_checkpoint_after_stage_record(self):
        self.context.inputs["topic"] = "AI"
        self.context.artifacts["result"] = {"summary": "completed"}
        self.context.metadata["source"] = "test"
        self._start_observer_stage()

        events = []
        save_stage_record = self.repository.save_stage_record
        save_checkpoint = self.repository.save_checkpoint

        def record_stage(record):
            events.append("stage")
            return save_stage_record(record)

        def record_checkpoint(checkpoint):
            events.append("checkpoint")
            return save_checkpoint(checkpoint)

        with (
            patch.object(
                self.repository,
                "save_stage_record",
                side_effect=record_stage,
            ),
            patch.object(
                self.repository,
                "save_checkpoint",
                side_effect=record_checkpoint,
            ),
        ):
            self.observer.on_stage_completed(
                "planning",
                1,
                datetime.now(timezone.utc),
            )

        attempts = self.repository.get_attempts(self.context.workflow_id)
        checkpoints = self.repository.get_checkpoints(
            attempts[0].execution_id
        )

        self.assertEqual(events, ["stage", "checkpoint"])
        self.assertEqual(len(checkpoints), 1)
        self.assertEqual(checkpoints[0].execution_id, attempts[0].execution_id)
        self.assertEqual(checkpoints[0].stage_order, 1)
        self.assertEqual(checkpoints[0].stage_name, "planning")
        self.assertEqual(checkpoints[0].checkpoint_sequence, 1)
        self.assertEqual(
            checkpoints[0].payload,
            {
                "inputs": {"topic": "AI"},
                "artifacts": {"result": {"summary": "completed"}},
                "metadata": {"source": "test"},
            },
        )

    def test_checkpoint_sequence_increments_for_completed_stages(self):
        self._start_observer_stage("planning", 1)
        self.observer.on_stage_completed(
            "planning",
            1,
            datetime.now(timezone.utc),
        )
        self.observer.on_stage_started(
            "generation",
            2,
            datetime.now(timezone.utc),
        )
        self.observer.on_stage_completed(
            "generation",
            2,
            datetime.now(timezone.utc),
        )

        attempts = self.repository.get_attempts(self.context.workflow_id)
        checkpoints = self.repository.get_checkpoints(
            attempts[0].execution_id
        )

        self.assertEqual(
            [item.checkpoint_sequence for item in checkpoints],
            [1, 2],
        )
        self.assertEqual(
            [item.stage_name for item in checkpoints],
            ["planning", "generation"],
        )

    def test_failed_stage_does_not_persist_checkpoint(self):
        self._start_observer_stage()
        self.observer.on_stage_failed(
            "planning",
            1,
            datetime.now(timezone.utc),
            "stage failed",
        )

        attempts = self.repository.get_attempts(self.context.workflow_id)
        checkpoints = self.repository.get_checkpoints(
            attempts[0].execution_id
        )
        records = self.repository.get_stage_records(
            attempts[0].execution_id
        )

        self.assertEqual(checkpoints, [])
        self.assertEqual(records[0].status, WorkflowStageStatus.FAILED)
        self.assertEqual(self.observer._checkpoint_sequence, 0)

    def test_snapshot_failure_preserves_completed_stage_without_checkpoint(self):
        self.context.artifacts["unsupported"] = object()
        self._start_observer_stage()

        with self.assertRaises(TypeError):
            self.observer.on_stage_completed(
                "planning",
                1,
                datetime.now(timezone.utc),
            )

        attempts = self.repository.get_attempts(self.context.workflow_id)
        checkpoints = self.repository.get_checkpoints(
            attempts[0].execution_id
        )
        records = self.repository.get_stage_records(
            attempts[0].execution_id
        )

        self.assertEqual(checkpoints, [])
        self.assertEqual(records[0].status, WorkflowStageStatus.COMPLETED)
        self.assertEqual(self.observer._checkpoint_sequence, 0)

    def test_checkpoint_repository_failure_preserves_sequence(self):
        self._start_observer_stage()
        failure = RuntimeError("checkpoint persistence failed")

        with patch.object(
            self.repository,
            "save_checkpoint",
            side_effect=failure,
        ):
            with self.assertRaises(RuntimeError) as raised:
                self.observer.on_stage_completed(
                    "planning",
                    1,
                    datetime.now(timezone.utc),
                )

        attempts = self.repository.get_attempts(self.context.workflow_id)
        checkpoints = self.repository.get_checkpoints(
            attempts[0].execution_id
        )
        records = self.repository.get_stage_records(
            attempts[0].execution_id
        )

        self.assertIs(raised.exception, failure)
        self.assertEqual(checkpoints, [])
        self.assertEqual(records[0].status, WorkflowStageStatus.COMPLETED)
        self.assertEqual(self.observer._checkpoint_sequence, 0)

    def test_atomic_start_failure_preserves_observer_state(self):
        self.observer.on_workflow_created(
            self.context.workflow_id,
            self.created_at,
        )
        failure = RuntimeError("Atomic start unavailable.")

        with patch.object(
            self.repository,
            "start_execution_attempt",
            side_effect=failure,
        ):
            with self.assertRaises(RuntimeError) as raised:
                self.observer.on_workflow_started(
                    self.context.workflow_id,
                    datetime.now(timezone.utc),
                )

        self.assertIs(raised.exception, failure)
        self.assertIsNotNone(self.observer._execution)
        self.assertIs(
            self.observer._execution.status,
            WorkflowStatus.PENDING,
        )
        self.assertIsNone(self.observer._attempt)

        persisted_execution = self.repository.get_by_id(
            self.context.workflow_id
        )
        self.assertIs(
            persisted_execution.status,
            WorkflowStatus.PENDING,
        )
        self.assertEqual(
            self.repository.get_attempts(self.context.workflow_id),
            [],
        )


if __name__ == "__main__":
    unittest.main()
