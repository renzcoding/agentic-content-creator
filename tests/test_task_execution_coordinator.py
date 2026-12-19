"""Test synchronous task execution coordination."""

import tempfile
import unittest
from unittest.mock import patch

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
        self.temp_directory = tempfile.TemporaryDirectory()
        self.idempotency_repository = SQLiteIdempotencyRepository(
            f"{self.temp_directory.name}/idempotency.db"
        )
        self.registry = AgentRegistry()
        self.agent = StubAgent()
        self.registry.register(self.agent)

        self.router = TaskRouter(self.registry)
        self.coordinator = TaskExecutionCoordinator(
            self.router,
            self.registry,
            idempotency_repository=self.idempotency_repository,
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

    def tearDown(self):
        self.temp_directory.cleanup()

    def test_validates_constructor_dependencies(self):
        with self.assertRaises(TypeError):
            TaskExecutionCoordinator(
                object(), self.registry,
                idempotency_repository=self.idempotency_repository,
            )

        with self.assertRaises(TypeError):
            TaskExecutionCoordinator(
                self.router, object(),
                idempotency_repository=self.idempotency_repository,
            )

        with self.assertRaises(TypeError):
            TaskExecutionCoordinator(
                self.router,
                self.registry,
            )

        with self.assertRaises(TypeError):
            TaskExecutionCoordinator(
                self.router,
                self.registry,
                idempotency_repository=object(),
            )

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
        coordinator = TaskExecutionCoordinator(
            router,
            registry,
            idempotency_repository=self.idempotency_repository,
        )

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


    def test_request_fingerprint_tracks_task_and_plan_inputs(self):
        original = self.coordinator._create_request_fingerprint(
            self.task,
            self.plan,
        )
        repeated = self.coordinator._create_request_fingerprint(
            self.task,
            self.plan,
        )
        changed_priority = BusinessTask(
            self.task.description,
            priority=1 if self.task.priority != 1 else 2,
            task_id=self.task.task_id,
        )
        changed_plan = TaskPlan(
            task_id=self.plan.task_id,
            required_capability_ids=("different_capability",),
            candidates=self.plan.candidates,
        )

        self.assertEqual(original, repeated)
        self.assertNotEqual(
            original,
            self.coordinator._create_request_fingerprint(
                changed_priority,
                self.plan,
            ),
        )
        self.assertNotEqual(
            original,
            self.coordinator._create_request_fingerprint(
                self.task,
                changed_plan,
            ),
        )

    def test_persists_successful_execution_outcome(self):
        execution = self.coordinator.execute(self.task, self.plan)

        operation = self.idempotency_repository.get_operation(
            self.coordinator.IDEMPOTENCY_SCOPE,
            self.coordinator.IDEMPOTENCY_OPERATION_TYPE,
            self.task.task_id,
        )

        self.assertIs(execution.status, TaskExecutionStatus.COMPLETED)
        self.assertIsNotNone(operation)
        self.assertIs(
            operation.status,
            IdempotencyOperationStatus.SUCCEEDED,
        )
        self.assertEqual(
            operation.result_payload,
            {"result": "Processed task"},
        )
        self.assertIsNone(operation.error)

    def test_persists_unknown_outcome_when_agent_raises(self):
        self.agent.error = RuntimeError("Agent execution failed")

        execution = self.coordinator.execute(self.task, self.plan)

        operation = self.idempotency_repository.get_operation(
            self.coordinator.IDEMPOTENCY_SCOPE,
            self.coordinator.IDEMPOTENCY_OPERATION_TYPE,
            self.task.task_id,
        )

        self.assertIs(execution.status, TaskExecutionStatus.FAILED)
        self.assertIsNotNone(operation)
        self.assertIs(
            operation.status,
            IdempotencyOperationStatus.UNKNOWN,
        )
        self.assertEqual(operation.error, "Agent execution failed")
        self.assertIsNone(operation.result_payload)

    def test_blocks_duplicate_execution_with_existing_successful_operation(self):
        first = self.coordinator.execute(self.task, self.plan)
        duplicate_task = BusinessTask(
            self.task.description,
            priority=self.task.priority,
            task_id=self.task.task_id,
        )

        second = self.coordinator.execute(duplicate_task, self.plan)

        self.assertIs(first.status, TaskExecutionStatus.COMPLETED)
        self.assertIs(second.status, TaskExecutionStatus.FAILED)
        self.assertIn("already exists", second.error)
        self.assertIs(duplicate_task.status, TaskStatus.PENDING)
        self.assertEqual(len(self.agent.received_tasks), 1)

    def test_blocks_conflicting_request_with_same_idempotency_key(self):
        self.coordinator.execute(self.task, self.plan)
        conflicting_task = BusinessTask(
            "A different task description",
            priority=self.task.priority,
            task_id=self.task.task_id,
        )

        execution = self.coordinator.execute(
            conflicting_task,
            self.plan,
        )

        self.assertIs(execution.status, TaskExecutionStatus.FAILED)
        self.assertIn("different request", execution.error)
        self.assertIs(conflicting_task.status, TaskStatus.PENDING)
        self.assertEqual(len(self.agent.received_tasks), 1)

    def test_blocks_duplicate_execution_after_unknown_outcome(self):
        self.agent.error = RuntimeError("Uncertain external outcome")
        self.coordinator.execute(self.task, self.plan)

        duplicate_task = BusinessTask(
            self.task.description,
            priority=self.task.priority,
            task_id=self.task.task_id,
        )
        execution = self.coordinator.execute(duplicate_task, self.plan)

        operation = self.idempotency_repository.get_operation(
            self.coordinator.IDEMPOTENCY_SCOPE,
            self.coordinator.IDEMPOTENCY_OPERATION_TYPE,
            self.task.task_id,
        )

        self.assertIs(execution.status, TaskExecutionStatus.FAILED)
        self.assertIn("unknown", execution.error.lower())
        self.assertIs(
            operation.status,
            IdempotencyOperationStatus.UNKNOWN,
        )
        self.assertIs(duplicate_task.status, TaskStatus.PENDING)
        self.assertEqual(len(self.agent.received_tasks), 1)

    def test_blocks_duplicate_when_outcome_persistence_fails(self):
        with patch.object(
            self.idempotency_repository,
            "finalize_operation",
            side_effect=RuntimeError("Persistence unavailable"),
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                "Persistence unavailable",
            ):
                self.coordinator.execute(self.task, self.plan)

        operation = self.idempotency_repository.get_operation(
            self.coordinator.IDEMPOTENCY_SCOPE,
            self.coordinator.IDEMPOTENCY_OPERATION_TYPE,
            self.task.task_id,
        )
        self.assertIs(
            operation.status,
            IdempotencyOperationStatus.PENDING,
        )
        self.assertIs(self.task.status, TaskStatus.IN_PROGRESS)

        duplicate_task = BusinessTask(
            self.task.description,
            priority=self.task.priority,
            task_id=self.task.task_id,
        )
        execution = self.coordinator.execute(duplicate_task, self.plan)

        self.assertIs(execution.status, TaskExecutionStatus.FAILED)
        self.assertIn("pending", execution.error.lower())
        self.assertIs(duplicate_task.status, TaskStatus.PENDING)
        self.assertEqual(len(self.agent.received_tasks), 1)

    def test_does_not_claim_operation_when_task_is_not_routed(self):
        empty_plan = TaskPlan(
            task_id=self.task.task_id,
            required_capability_ids=("content_planning",),
            candidates=(),
        )

        execution = self.coordinator.execute(self.task, empty_plan)

        operation = self.idempotency_repository.get_operation(
            self.coordinator.IDEMPOTENCY_SCOPE,
            self.coordinator.IDEMPOTENCY_OPERATION_TYPE,
            self.task.task_id,
        )

        self.assertIs(execution.status, TaskExecutionStatus.NOT_ROUTED)
        self.assertIsNone(operation)
        self.assertIs(self.task.status, TaskStatus.PENDING)
        self.assertEqual(self.agent.received_tasks, [])



if __name__ == "__main__":
    unittest.main()
