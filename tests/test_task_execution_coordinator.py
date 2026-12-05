"""Test synchronous task execution coordination."""

import unittest

from app.agents.base_agent import BaseAgent
from app.core.agent_registry import AgentRegistry
from app.tasks import (
    BusinessTask,
    TaskExecutionCoordinator,
    TaskExecutionStatus,
    TaskPlan,
    TaskPlanCandidate,
    TaskRouter,
    TaskStatus,
)


class StubAgent(BaseAgent):
    """Provide a controllable Agent for coordinator testing."""

    def __init__(self, name="Test Agent", output="Processed task", error=None):
        super().__init__(name, "Testing")
        self.output = output
        self.error = error
        self.received_tasks = []

    def run(self, task: str) -> str:
        self.received_tasks.append(task)

        if self.error is not None:
            raise self.error

        return self.output


class UnregisterAfterFirstLookupRegistry(AgentRegistry):
    """Simulate an Agent being unregistered between routing and execution."""

    def __init__(self):
        super().__init__()
        self.lookup_count = 0

    def get(self, agent_id):
        self.lookup_count += 1

        if self.lookup_count == 2:
            self.unregister(agent_id)

        return super().get(agent_id)


class TestTaskExecutionCoordinator(unittest.TestCase):
    """Test routing, execution, and task lifecycle coordination."""

    def setUp(self):
        self.registry = AgentRegistry()
        self.agent = StubAgent()
        self.registry.register(self.agent)

        self.router = TaskRouter(self.registry)
        self.coordinator = TaskExecutionCoordinator(
            self.router,
            self.registry,
        )

        self.task = BusinessTask("Create a content plan")
        self.plan = TaskPlan(
            task_id=self.task.task_id,
            required_capability_ids=("content_planning",),
            candidates=(
                TaskPlanCandidate(
                    agent_id=self.agent.agent_id,
                    matched_capability_ids=("content_planning",),
                ),
            ),
        )

    def test_validates_constructor_dependencies(self):
        with self.assertRaises(TypeError):
            TaskExecutionCoordinator(object(), self.registry)

        with self.assertRaises(TypeError):
            TaskExecutionCoordinator(self.router, object())

    def test_rejects_invalid_task(self):
        with self.assertRaises(TypeError):
            self.coordinator.execute(object(), self.plan)

    def test_rejects_invalid_plan(self):
        with self.assertRaises(TypeError):
            self.coordinator.execute(self.task, object())

    def test_rejects_mismatched_task_id(self):
        other_task = BusinessTask("Another task")

        with self.assertRaises(ValueError):
            self.coordinator.execute(other_task, self.plan)

        self.assertIs(other_task.status, TaskStatus.PENDING)

    def test_rejects_task_that_is_not_pending(self):
        self.task.start()

        with self.assertRaises(ValueError):
            self.coordinator.execute(self.task, self.plan)

        self.assertIs(self.task.status, TaskStatus.IN_PROGRESS)
        self.assertEqual(self.agent.received_tasks, [])

    def test_executes_task_with_first_available_agent(self):
        execution = self.coordinator.execute(self.task, self.plan)

        self.assertIs(
            execution.status,
            TaskExecutionStatus.COMPLETED,
        )
        self.assertEqual(execution.task_id, self.task.task_id)
        self.assertEqual(execution.agent_id, self.agent.agent_id)
        self.assertEqual(execution.result, "Processed task")
        self.assertTrue(execution.is_routed)
        self.assertTrue(execution.is_successful)

        self.assertIs(self.task.status, TaskStatus.COMPLETED)
        self.assertEqual(self.task.result, "Processed task")
        self.assertEqual(
            self.agent.received_tasks,
            ["Create a content plan"],
        )

    def test_preserves_task_description_when_executing(self):
        self.coordinator.execute(self.task, self.plan)

        self.assertEqual(
            self.agent.received_tasks[0],
            self.task.description,
        )

    def test_normalizes_agent_output_through_business_task(self):
        self.agent.output = "  Generated content  "

        execution = self.coordinator.execute(self.task, self.plan)

        self.assertEqual(execution.result, "Generated content")
        self.assertEqual(self.task.result, "Generated content")

    def test_returns_not_routed_when_plan_has_no_candidates(self):
        empty_plan = TaskPlan(
            task_id=self.task.task_id,
            required_capability_ids=("content_planning",),
            candidates=(),
        )

        execution = self.coordinator.execute(self.task, empty_plan)

        self.assertIs(
            execution.status,
            TaskExecutionStatus.NOT_ROUTED,
        )
        self.assertIsNone(execution.agent_id)
        self.assertIsNone(execution.result)
        self.assertIsNone(execution.error)
        self.assertIs(self.task.status, TaskStatus.PENDING)
        self.assertEqual(self.agent.received_tasks, [])

    def test_returns_not_routed_when_candidates_are_unregistered(self):
        self.registry.unregister(self.agent.agent_id)

        execution = self.coordinator.execute(self.task, self.plan)

        self.assertIs(
            execution.status,
            TaskExecutionStatus.NOT_ROUTED,
        )
        self.assertIs(self.task.status, TaskStatus.PENDING)

    def test_returns_not_routed_if_agent_disappears_before_execution(self):
        registry = UnregisterAfterFirstLookupRegistry()
        agent = StubAgent()
        registry.register(agent)

        router = TaskRouter(registry)
        coordinator = TaskExecutionCoordinator(router, registry)

        task = BusinessTask("Create a content plan")
        plan = TaskPlan(
            task_id=task.task_id,
            required_capability_ids=("content_planning",),
            candidates=(
                TaskPlanCandidate(
                    agent_id=agent.agent_id,
                    matched_capability_ids=("content_planning",),
                ),
            ),
        )

        execution = coordinator.execute(task, plan)

        self.assertIs(
            execution.status,
            TaskExecutionStatus.NOT_ROUTED,
        )
        self.assertIsNone(execution.agent_id)
        self.assertIs(task.status, TaskStatus.PENDING)
        self.assertEqual(agent.received_tasks, [])

    def test_marks_task_failed_when_agent_raises_exception(self):
        self.agent.error = RuntimeError("Agent execution failed")

        execution = self.coordinator.execute(self.task, self.plan)

        self.assertIs(execution.status, TaskExecutionStatus.FAILED)
        self.assertEqual(execution.agent_id, self.agent.agent_id)
        self.assertEqual(execution.error, "Agent execution failed")
        self.assertIsNone(execution.result)

        self.assertIs(self.task.status, TaskStatus.FAILED)
        self.assertEqual(self.task.error, "Agent execution failed")
        self.assertIsNone(self.task.result)

    def test_marks_task_failed_when_agent_returns_empty_output(self):
        self.agent.output = "   "

        execution = self.coordinator.execute(self.task, self.plan)

        self.assertIs(execution.status, TaskExecutionStatus.FAILED)
        self.assertEqual(
            execution.error,
            "Agent returned an empty or non-string result.",
        )
        self.assertIs(self.task.status, TaskStatus.FAILED)

    def test_marks_task_failed_when_agent_returns_non_string(self):
        self.agent.output = 123

        execution = self.coordinator.execute(self.task, self.plan)

        self.assertIs(execution.status, TaskExecutionStatus.FAILED)
        self.assertIs(self.task.status, TaskStatus.FAILED)

    def test_uses_exception_class_when_exception_message_is_empty(self):
        self.agent.error = RuntimeError()

        execution = self.coordinator.execute(self.task, self.plan)

        self.assertEqual(execution.error, "RuntimeError")
        self.assertEqual(self.task.error, "RuntimeError")

    def test_does_not_execute_agent_when_task_is_not_routed(self):
        empty_plan = TaskPlan(
            task_id=self.task.task_id,
            required_capability_ids=("content_planning",),
            candidates=(),
        )

        self.coordinator.execute(self.task, empty_plan)

        self.assertEqual(self.agent.received_tasks, [])

    def test_does_not_execute_agent_more_than_once_for_completed_task(self):
        self.coordinator.execute(self.task, self.plan)

        with self.assertRaises(ValueError):
            self.coordinator.execute(self.task, self.plan)

        self.assertEqual(len(self.agent.received_tasks), 1)

    def test_does_not_modify_agent_registry(self):
        original_agents = self.registry.list_agents()

        self.coordinator.execute(self.task, self.plan)

        self.assertEqual(self.registry.list_agents(), original_agents)


if __name__ == "__main__":
    unittest.main()
