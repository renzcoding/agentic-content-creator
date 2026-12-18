"""Test workflow observability integration with application services."""

import tempfile
import unittest
from pathlib import Path

from app.application.workflow_execution_persistence_service import (
    WorkflowExecutionPersistenceService,
)
from app.application.application_container import create_application_container
from app.infrastructure.observability.standard_logging_adapter import (
    StandardLoggingAdapter,
)
from app.workflows.sqlite_workflow_execution_repository import (
    SQLiteWorkflowExecutionRepository,
)
from app.workflows.workflow_context import WorkflowContext
from app.workflows.workflow_lifecycle_manager_factory import (
    WorkflowLifecycleManagerFactory,
)
from app.workflows.workflow_orchestrator import WorkflowOrchestrator
from app.workflows.workflow_stage_handler import WorkflowStageHandler
from app.workflows.workflow_status import WorkflowStatus


class CapturingLogger:
    def __init__(self):
        self.events = []

    def log_event(self, event, fields=None):
        self.events.append((event, dict(fields or {})))


class SuccessfulHandler(WorkflowStageHandler):
    @property
    def stage_name(self):
        return "planning"

    def execute(self, context):
        return "completed"


class TestWorkflowObservabilityIntegration(unittest.TestCase):
    def test_service_emits_workflow_and_stage_events(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = SQLiteWorkflowExecutionRepository(
                str(Path(directory) / "workflow.db")
            )
            logger = CapturingLogger()
            orchestrator = WorkflowOrchestrator(
                [SuccessfulHandler()],
                lifecycle_manager_factory=WorkflowLifecycleManagerFactory(),
            )
            service = WorkflowExecutionPersistenceService(
                workflow_orchestrator=orchestrator,
                workflow_execution_repository=repository,
                observability_logger=logger,
            )

            context = WorkflowContext()
            result = service.execute(context)

            self.assertEqual(result.status, WorkflowStatus.COMPLETED)
            names = [event for event, _ in logger.events]
            self.assertEqual(
                names,
                [
                    "workflow.created",
                    "workflow.started",
                    "workflow.stage.started",
                    "workflow.stage.completed",
                    "workflow.completed",
                ],
            )
            self.assertTrue(
                all(fields["workflow_id"] == context.workflow_id
                    for _, fields in logger.events
                    if "workflow_id" in fields)
            )

    def test_direct_service_without_logger_remains_supported(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = SQLiteWorkflowExecutionRepository(
                str(Path(directory) / "workflow.db")
            )
            orchestrator = WorkflowOrchestrator(
                [SuccessfulHandler()],
                lifecycle_manager_factory=WorkflowLifecycleManagerFactory(),
            )
            service = WorkflowExecutionPersistenceService(
                workflow_orchestrator=orchestrator,
                workflow_execution_repository=repository,
            )

            result = service.execute()

            self.assertEqual(result.status, WorkflowStatus.COMPLETED)

    def test_container_shares_logger_with_persistence_service(self):
        container = create_application_container()

        self.assertIsInstance(
            container.workflow_observability_logger,
            StandardLoggingAdapter,
        )
        self.assertIs(
            container.workflow_execution_persistence_service._observability_logger,
            container.workflow_observability_logger,
        )


if __name__ == "__main__":
    unittest.main()
