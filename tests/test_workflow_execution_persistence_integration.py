"""End-to-end tests for workflow execution persistence integration."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.agents.base_agent import BaseAgent
from app.application import create_application_container
from app.tasks import AgentCapability, TaskStatus
from app.workflows import WorkflowContext, WorkflowStatus
from app.workflows.sqlite_workflow_execution_repository import (
    SQLiteWorkflowExecutionRepository,
)
from app.workflows.workflow_stage_status import WorkflowStageStatus

class TestWorkflowExecutionPersistenceIntegration(unittest.TestCase):
    """Verify the composed application persists complete workflow executions."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = Path(self.temp_dir.name) / "workflow.db"
        self.database_path_patch = patch(
            "app.application.application_container.WORKFLOW_SQLITE_PATH",
            str(self.database_path),
        )
        self.database_path_patch.start()
        self.container = create_application_container()

    def tearDown(self):
        self.database_path_patch.stop()
        self.temp_dir.cleanup()

    def _register_agent_and_capability(self):
        class StubAgent(BaseAgent):
            def __init__(self):
                super().__init__(
                    name="Persistence Integration Agent",
                    role="executor",
                )
                self.received_tasks = []

            def run(self, task):
                self.received_tasks.append(task)
                return "Integration task completed"

        capability = AgentCapability(
            name="Persistence Integration",
            description="Execute persistence integration test tasks",
        )
        self.container.agent_capability_registry.register(capability)

        agent = StubAgent()
        self.container.agent_registry.register(agent)
        self.container.agent_capability_assignment_registry.assign(
            agent.agent_id,
            capability.capability_id,
        )
        return agent, capability

    def _create_task_context(self, description, capability, metadata=None):
        task = self.container.task_application_service.create_task(description)
        context = WorkflowContext(
            inputs={
                "task_id": task.task_id,
                "required_capability_ids": [capability.capability_id],
            },
            metadata=metadata if metadata is not None else {},
        )
        return task, context

    def _assert_persisted_execution(self, repository, workflow_id, status):
        execution = repository.get_by_id(workflow_id)
        self.assertIsNotNone(execution)
        self.assertIs(execution.status, status)

        attempts = repository.get_attempts(workflow_id)
        self.assertEqual(len(attempts), 1)
        attempt = attempts[0]
        self.assertEqual(attempt.workflow_id, workflow_id)
        self.assertIs(attempt.status, status)
        self.assertEqual(attempt.attempt_number, 1)
        self.assertIsNotNone(attempt.finished_at)
        self.assertEqual(execution.updated_at, attempt.finished_at)

        stage_records = repository.get_stage_records(attempt.execution_id)
        self.assertEqual(len(stage_records), 1)
        stage_record = stage_records[0]
        self.assertEqual(stage_record.execution_id, attempt.execution_id)
        self.assertEqual(stage_record.stage_name, "task_execution")
        self.assertEqual(stage_record.stage_order, 1)
        self.assertIsNotNone(stage_record.started_at)
        self.assertIsNotNone(stage_record.finished_at)
        self.assertLessEqual(stage_record.started_at, stage_record.finished_at)
        return execution, attempt, stage_record

    def test_persists_successful_task_backed_workflow_end_to_end(self):
        agent, capability = self._register_agent_and_capability()
        metadata = {
            "source": "m52.12.5-success",
            "settings": {"mode": "integration"},
        }
        task, context = self._create_task_context(
            "Complete a persisted integration task",
            capability,
            metadata=metadata,
        )

        result = self.container.workflow_execution_persistence_service.execute(
            context
        )

        self.assertIs(result.status, WorkflowStatus.COMPLETED)
        self.assertEqual(result.workflow_id, context.workflow_id)
        self.assertIs(task.status, TaskStatus.COMPLETED)
        self.assertEqual(
            agent.received_tasks,
            ["Complete a persisted integration task"],
        )
        self.assertIn("task_plan", context.artifacts)
        self.assertIn("task_execution_result", context.artifacts)

        execution, attempt, stage_record = self._assert_persisted_execution(
            self.container.workflow_execution_repository,
            context.workflow_id,
            WorkflowStatus.COMPLETED,
        )
        self.assertEqual(execution.metadata, context.metadata)
        self.assertIs(stage_record.status, WorkflowStageStatus.COMPLETED)
        self.assertIsNone(stage_record.error)
        self.assertIsNone(attempt.error)
        self.assertIsNotNone(attempt.finished_at)

    def test_persists_failed_task_backed_workflow_end_to_end(self):
        capability = AgentCapability(
            name="Unassigned Persistence Capability",
            description="A capability with no assigned Agent",
        )
        self.container.agent_capability_registry.register(capability)
        task, context = self._create_task_context(
            "Fail a persisted integration task",
            capability,
        )

        result = self.container.workflow_execution_persistence_service.execute(
            context
        )

        self.assertIs(result.status, WorkflowStatus.FAILED)
        self.assertEqual(result.workflow_id, context.workflow_id)
        self.assertIs(task.status, TaskStatus.PENDING)
        self.assertIn("could not be routed", result.error.lower())

        _, attempt, stage_record = self._assert_persisted_execution(
            self.container.workflow_execution_repository,
            context.workflow_id,
            WorkflowStatus.FAILED,
        )
        self.assertIs(stage_record.status, WorkflowStageStatus.FAILED)
        self.assertTrue(stage_record.error)
        self.assertEqual(attempt.error, result.error)
        self.assertIsNotNone(attempt.finished_at)

    def test_sequential_executions_have_isolated_persistence_identity(self):
        agent, capability = self._register_agent_and_capability()
        first_metadata = {"execution_label": "first"}
        second_metadata = {"execution_label": "second"}
        first_task, first_context = self._create_task_context(
            "Execute first isolated workflow",
            capability,
            metadata=first_metadata,
        )
        second_task, second_context = self._create_task_context(
            "Execute second isolated workflow",
            capability,
            metadata=second_metadata,
        )

        service = self.container.workflow_execution_persistence_service
        first_result = service.execute(first_context)
        second_result = service.execute(second_context)

        self.assertIs(first_result.status, WorkflowStatus.COMPLETED)
        self.assertIs(second_result.status, WorkflowStatus.COMPLETED)
        self.assertNotEqual(first_context.workflow_id, second_context.workflow_id)
        self.assertEqual(first_result.workflow_id, first_context.workflow_id)
        self.assertEqual(second_result.workflow_id, second_context.workflow_id)
        self.assertIs(first_task.status, TaskStatus.COMPLETED)
        self.assertIs(second_task.status, TaskStatus.COMPLETED)
        self.assertEqual(
            agent.received_tasks,
            [
                "Execute first isolated workflow",
                "Execute second isolated workflow",
            ],
        )

        repository = self.container.workflow_execution_repository
        first_execution, first_attempt, first_stage = self._assert_persisted_execution(
            repository,
            first_context.workflow_id,
            WorkflowStatus.COMPLETED,
        )
        second_execution, second_attempt, second_stage = self._assert_persisted_execution(
            repository,
            second_context.workflow_id,
            WorkflowStatus.COMPLETED,
        )
        self.assertEqual(first_execution.metadata, first_context.metadata)
        self.assertEqual(second_execution.metadata, second_context.metadata)
        self.assertNotEqual(first_execution.metadata, second_execution.metadata)
        self.assertNotEqual(first_attempt.execution_id, second_attempt.execution_id)
        self.assertEqual(first_stage.execution_id, first_attempt.execution_id)
        self.assertEqual(second_stage.execution_id, second_attempt.execution_id)
        self.assertEqual(len(repository.list_all()), 2)

    def test_atomic_attempt_start_failure_preserves_pending_workflow(self):
        agent, capability = self._register_agent_and_capability()
        task, context = self._create_task_context(
            "Do not execute when attempt persistence fails",
            capability,
        )
        failure = RuntimeError("attempt persistence unavailable")

        with patch.object(
            self.container.workflow_execution_repository,
            "start_execution_attempt",
            side_effect=failure,
        ):
            with self.assertRaises(RuntimeError) as raised:
                self.container.workflow_execution_persistence_service.execute(
                    context
                )

        self.assertIs(raised.exception, failure)

        execution = self.container.workflow_execution_repository.get_by_id(
            context.workflow_id
        )
        self.assertIsNotNone(execution)
        self.assertIs(execution.status, WorkflowStatus.PENDING)

        attempts = self.container.workflow_execution_repository.get_attempts(
            context.workflow_id
        )
        self.assertEqual(attempts, [])

        self.assertIs(task.status, TaskStatus.PENDING)
        self.assertEqual(agent.received_tasks, [])

    def test_persisted_records_survive_repository_reconstruction(self):
        _, capability = self._register_agent_and_capability()
        metadata = {"source": "repository-reload-test"}
        task, context = self._create_task_context(
            "Reload records from a new repository instance",
            capability,
            metadata=metadata,
        )

        result = self.container.workflow_execution_persistence_service.execute(
            context
        )
        self.assertIs(result.status, WorkflowStatus.COMPLETED)
        self.assertIs(task.status, TaskStatus.COMPLETED)

        reloaded_repository = SQLiteWorkflowExecutionRepository(
            str(self.database_path)
        )
        execution, attempt, stage_record = self._assert_persisted_execution(
            reloaded_repository,
            context.workflow_id,
            WorkflowStatus.COMPLETED,
        )

        self.assertEqual(execution.workflow_id, context.workflow_id)
        self.assertEqual(execution.metadata, context.metadata)
        self.assertEqual(attempt.workflow_id, context.workflow_id)
        self.assertEqual(stage_record.execution_id, attempt.execution_id)
        self.assertIs(stage_record.status, WorkflowStageStatus.COMPLETED)

if __name__ == "__main__":
    unittest.main()
