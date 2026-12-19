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
