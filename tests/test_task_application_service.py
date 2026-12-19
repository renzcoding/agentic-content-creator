"""Test application-level task management use cases."""

import tempfile
import unittest

from app.agents.base_agent import BaseAgent
from app.core.agent_registry import AgentRegistry
from app.workflows.sqlite_idempotency_repository import (
    SQLiteIdempotencyRepository,
)
from app.tasks.task_execution_result import TaskExecutionResult
from app.tasks import (
    AgentCapability,
    AgentCapabilityAssignmentRegistry,
    AgentCapabilityRegistry,
    BusinessTask,
    TaskExecutionCoordinator,
    TaskExecutionStatus,
    TaskPlan,
    TaskPlanner,
    TaskRegistry,
    TaskRouter,
    TaskStatus,
)
from app.application.task_application_service import TaskApplicationService


class StubAgent(BaseAgent):
    """Provide a predictable registered Agent."""

    def __init__(self):
        super().__init__(
            name="Task Executor",
            role="task_executor",
        )
        self.received_tasks = []

    def run(self, task: str) -> str:
        self.received_tasks.append(task)
        return "Task completed"


class TestTaskApplicationService(unittest.TestCase):
    """Test task creation, planning, and execution boundaries."""

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.idempotency_repository = SQLiteIdempotencyRepository(
            f"{self.temp_directory.name}/idempotency.db"
        )
        self.agent_registry = AgentRegistry()
        self.capability_registry = AgentCapabilityRegistry()
        self.assignment_registry = AgentCapabilityAssignmentRegistry(
            self.agent_registry,
            self.capability_registry,
        )

        self.capability = AgentCapability(
            name="Task Execution",
            description="Execute business tasks",
        )
        self.capability_registry.register(self.capability)

        self.agent = StubAgent()
        self.agent_registry.register(self.agent)
        self.assignment_registry.assign(
            self.agent.agent_id,
            self.capability.capability_id,
        )

        self.task_registry = TaskRegistry()
        self.task_planner = TaskPlanner(
            self.agent_registry,
            self.capability_registry,
            self.assignment_registry,
        )
        self.task_router = TaskRouter(self.agent_registry)
        self.coordinator = TaskExecutionCoordinator(
            self.task_router,
            self.agent_registry,
            self.task_registry,
            idempotency_repository=self.idempotency_repository,
        )

        self.service = TaskApplicationService(
            self.task_registry,
            self.task_planner,
            self.coordinator,
        )

    def tearDown(self):
        self.temp_directory.cleanup()

    def test_validates_constructor_dependencies(self):
        with self.assertRaises(TypeError):
            TaskApplicationService(
                object(),
                self.task_planner,
                self.coordinator,
            )

        with self.assertRaises(TypeError):
            TaskApplicationService(
                self.task_registry,
                object(),
                self.coordinator,
            )

        with self.assertRaises(TypeError):
            TaskApplicationService(
                self.task_registry,
                self.task_planner,
                object(),
            )

    def test_creates_and_registers_task(self):
        task = self.service.create_task(
            "Prepare a business report",
            priority=2,
        )

        self.assertIsInstance(task, BusinessTask)
        self.assertEqual(task.description, "Prepare a business report")
        self.assertEqual(task.priority, 2)
        self.assertIs(task.status, TaskStatus.PENDING)
        self.assertIs(self.task_registry.get(task.task_id), task)

    def test_rejects_invalid_task_description(self):
        with self.assertRaises(ValueError):
            self.service.create_task(" ")

        self.assertEqual(self.task_registry.list_tasks(), [])

    def test_rejects_invalid_task_priority(self):
        with self.assertRaises(ValueError):
            self.service.create_task("Prepare a report", priority=6)

        self.assertEqual(self.task_registry.list_tasks(), [])

    def test_plans_registered_task(self):
        task = self.service.create_task("Execute a business task")

        plan = self.service.plan_task(
            task.task_id,
            [self.capability.capability_id],
        )

        self.assertEqual(plan.task_id, task.task_id)
        self.assertEqual(len(plan.candidates), 1)
        self.assertEqual(
            plan.candidates[0].agent_id,
            self.agent.agent_id,
        )

    def test_rejects_planning_unknown_task(self):
        with self.assertRaises(LookupError):
            self.service.plan_task(
                "00000000-0000-4000-8000-000000000000",
                [self.capability.capability_id],
            )

    def test_preserves_planner_capability_validation(self):
        task = self.service.create_task("Execute a business task")

        with self.assertRaises(ValueError):
            self.service.plan_task(
                task.task_id,
                ["unknown_capability"],
            )

    def test_executes_registered_task(self):
        task = self.service.create_task("Execute a business task")
        plan = self.service.plan_task(
            task.task_id,
            [self.capability.capability_id],
        )

        result = self.service.execute_task(task.task_id, plan)

        self.assertIsInstance(result, TaskExecutionResult)
        self.assertIs(result.status, TaskExecutionStatus.COMPLETED)
        self.assertIs(task.status, TaskStatus.COMPLETED)
        self.assertEqual(task.result, "Task completed")
        self.assertEqual(
            self.agent.received_tasks,
            ["Execute a business task"],
        )

    def test_preserves_not_routed_behavior(self):
        task = self.service.create_task("Execute an unsupported task")
        plan = TaskPlan(
            task_id=task.task_id,
            required_capability_ids=("unsupported",),
            candidates=(),
        )

        result = self.service.execute_task(task.task_id, plan)

        self.assertIs(result.status, TaskExecutionStatus.NOT_ROUTED)
        self.assertIs(task.status, TaskStatus.PENDING)
        self.assertEqual(self.agent.received_tasks, [])

    def test_preserves_mismatched_plan_validation(self):
        task = self.service.create_task("Execute a business task")
        another_task = self.service.create_task("Another business task")
        plan = self.service.plan_task(
            task.task_id,
            [self.capability.capability_id],
        )

        with self.assertRaises(ValueError):
            self.service.execute_task(another_task.task_id, plan)

        self.assertIs(task.status, TaskStatus.PENDING)
        self.assertIs(another_task.status, TaskStatus.PENDING)

    def test_preserves_completed_task_execution_restriction(self):
        task = self.service.create_task("Execute a business task")
        plan = self.service.plan_task(
            task.task_id,
            [self.capability.capability_id],
        )

        self.service.execute_task(task.task_id, plan)

        with self.assertRaises(ValueError):
            self.service.execute_task(task.task_id, plan)

        self.assertEqual(len(self.agent.received_tasks), 1)


if __name__ == "__main__":
    unittest.main()
