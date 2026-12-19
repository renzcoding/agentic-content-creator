"""Test TaskRegistry integration with task execution coordination."""

import tempfile
import unittest

from app.agents.base_agent import BaseAgent
from app.core.agent_registry import AgentRegistry
from app.workflows.sqlite_idempotency_repository import (
    SQLiteIdempotencyRepository,
)
from app.workflows.idempotency_operation_status import (
    IdempotencyOperationStatus,
)
from app.tasks import (
    BusinessTask,
    TaskExecutionCoordinator,
    TaskExecutionStatus,
    TaskPlan,
    TaskPlanCandidate,
    TaskRegistry,
    TaskRouter,
    TaskStatus,
)


class StubAgent(BaseAgent):
    """Provide a predictable Agent for registered execution tests."""

    def __init__(self):
        super().__init__("Registered Executor", "Testing")
        self.received_tasks = []

    def run(self, task: str) -> str:
        self.received_tasks.append(task)
        return "Registered task completed"


class TestRegisteredTaskExecution(unittest.TestCase):
    """Test execution of tasks retrieved from TaskRegistry."""

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.idempotency_repository = SQLiteIdempotencyRepository(
            f"{self.temp_directory.name}/idempotency.db"
        )
        self.agent_registry = AgentRegistry()
        self.agent = StubAgent()
        self.agent_registry.register(self.agent)

        self.task_registry = TaskRegistry()
        self.task = BusinessTask("Prepare a registered task")
        self.task_registry.register(self.task)

        self.router = TaskRouter(self.agent_registry)
        self.coordinator = TaskExecutionCoordinator(
            self.router,
            self.agent_registry,
            self.task_registry,
            idempotency_repository=self.idempotency_repository,
        )

        self.plan = TaskPlan(
            task_id=self.task.task_id,
            required_capability_ids=("task_execution",),
            candidates=(
                TaskPlanCandidate(
                    agent_id=self.agent.agent_id,
                    matched_capability_ids=("task_execution",),
                ),
            ),
        )

    def tearDown(self):
        self.temp_directory.cleanup()

    def test_executes_task_retrieved_from_registry(self):
        result = self.coordinator.execute_registered(
            self.task.task_id,
            self.plan,
        )

        self.assertIs(result.status, TaskExecutionStatus.COMPLETED)
        self.assertEqual(result.task_id, self.task.task_id)
        self.assertEqual(result.result, "Registered task completed")
        self.assertIs(self.task.status, TaskStatus.COMPLETED)
        self.assertEqual(
            self.agent.received_tasks,
            ["Prepare a registered task"],
        )
        operation = self.idempotency_repository.get_operation(
            self.coordinator.IDEMPOTENCY_SCOPE,
            self.coordinator.IDEMPOTENCY_OPERATION_TYPE,
            self.task.task_id,
        )
        self.assertIsNotNone(operation)
        self.assertIs(
            operation.status,
            IdempotencyOperationStatus.SUCCEEDED,
        )

    def test_uses_same_registered_task_instance(self):
        self.coordinator.execute_registered(
            self.task.task_id,
            self.plan,
        )

        self.assertIs(
            self.task_registry.get(self.task.task_id),
            self.task,
        )
        self.assertEqual(
            self.task_registry.get(self.task.task_id).result,
            "Registered task completed",
        )

    def test_rejects_registered_execution_without_task_registry(self):
        coordinator = TaskExecutionCoordinator(
            self.router,
            self.agent_registry,
            idempotency_repository=self.idempotency_repository,
        )

        with self.assertRaises(RuntimeError):
            coordinator.execute_registered(
                self.task.task_id,
                self.plan,
            )

        self.assertIs(self.task.status, TaskStatus.PENDING)
        self.assertEqual(self.agent.received_tasks, [])

    def test_rejects_unknown_registered_task(self):
        unknown_task = BusinessTask("Unknown task")

        with self.assertRaises(LookupError):
            self.coordinator.execute_registered(
                unknown_task.task_id,
                self.plan,
            )

        self.assertIs(self.task.status, TaskStatus.PENDING)
        self.assertEqual(self.agent.received_tasks, [])

    def test_rejects_plan_for_different_task(self):
        other_task = BusinessTask("Another registered task")
        self.task_registry.register(other_task)

        with self.assertRaises(ValueError):
            self.coordinator.execute_registered(
                other_task.task_id,
                self.plan,
            )

        self.assertIs(other_task.status, TaskStatus.PENDING)
        self.assertIs(self.task.status, TaskStatus.PENDING)
        self.assertEqual(self.agent.received_tasks, [])

    def test_rejects_invalid_task_registry_dependency(self):
        with self.assertRaises(TypeError):
            TaskExecutionCoordinator(
                self.router,
                self.agent_registry,
                object(),
                idempotency_repository=self.idempotency_repository,
            )

    def test_rejects_invalid_task_id(self):
        with self.assertRaises(TypeError):
            self.coordinator.execute_registered(
                None,
                self.plan,
            )

        with self.assertRaises(ValueError):
            self.coordinator.execute_registered(
                " ",
                self.plan,
            )

        self.assertIs(self.task.status, TaskStatus.PENDING)

    def test_registered_task_remains_available_after_execution(self):
        self.coordinator.execute_registered(
            self.task.task_id,
            self.plan,
        )

        self.assertIs(
            self.task_registry.get(self.task.task_id),
            self.task,
        )
        self.assertEqual(
            self.task_registry.list_tasks(),
            [self.task],
        )


if __name__ == "__main__":
    unittest.main()
