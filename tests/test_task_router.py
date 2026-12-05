"""Test deterministic business task routing."""

import unittest

from app.agents.base_agent import BaseAgent
from app.core.agent_registry import AgentRegistry
from app.tasks.business_task import BusinessTask
from app.tasks.task_plan import TaskPlan, TaskPlanCandidate
from app.tasks.task_route import TaskRoute
from app.tasks.task_router import TaskRouter


class StubAgent(BaseAgent):
    """Provide a lightweight Agent for router tests."""

    def __init__(self, name):
        super().__init__(name, "Task routing test Agent")
        self.run_calls = []

    def run(self, task: str) -> str:
        """Record execution attempts for verification."""
        self.run_calls.append(task)
        return task


class TestTaskRouter(unittest.TestCase):
    """Test deterministic Agent selection from task plans."""

    def setUp(self):
        """Create a registry, Agents, task, and router."""
        self.agent_registry = AgentRegistry()

        self.first_agent = StubAgent("First Agent")
        self.second_agent = StubAgent("Second Agent")
        self.third_agent = StubAgent("Third Agent")

        for agent in (
            self.first_agent,
            self.second_agent,
            self.third_agent,
        ):
            self.agent_registry.register(agent)

        self.task = BusinessTask("Create a content package")
        self.router = TaskRouter(self.agent_registry)

    def create_plan(self, agent_ids):
        """Create a task plan with candidates in the supplied order."""
        candidates = tuple(
            TaskPlanCandidate(
                agent_id=agent_id,
                matched_capability_ids=("capability-001",),
            )
            for agent_id in agent_ids
        )

        return TaskPlan(
            task_id=self.task.task_id,
            required_capability_ids=("capability-001",),
            candidates=candidates,
        )

    def test_rejects_invalid_agent_registry(self):
        with self.assertRaises(TypeError):
            TaskRouter(object())

    def test_rejects_invalid_task_plan(self):
        with self.assertRaises(TypeError):
            self.router.route("not a task plan")

    def test_selects_first_available_candidate(self):
        plan = self.create_plan([
            self.first_agent.agent_id,
            self.second_agent.agent_id,
        ])

        route = self.router.route(plan)

        self.assertIsInstance(route, TaskRoute)
        self.assertEqual(route.task_id, self.task.task_id)
        self.assertEqual(route.agent_id, self.first_agent.agent_id)
        self.assertTrue(route.is_routed)

    def test_preserves_candidate_order(self):
        plan = self.create_plan([
            self.third_agent.agent_id,
            self.first_agent.agent_id,
            self.second_agent.agent_id,
        ])

        route = self.router.route(plan)

        self.assertEqual(route.agent_id, self.third_agent.agent_id)

    def test_skips_unregistered_candidate(self):
        plan = self.create_plan([
            self.first_agent.agent_id,
            self.second_agent.agent_id,
        ])
        self.agent_registry.unregister(self.first_agent.agent_id)

        route = self.router.route(plan)

        self.assertEqual(route.agent_id, self.second_agent.agent_id)

    def test_returns_unrouted_result_for_empty_plan(self):
        plan = self.create_plan([])

        route = self.router.route(plan)

        self.assertEqual(route.task_id, self.task.task_id)
        self.assertIsNone(route.agent_id)
        self.assertFalse(route.is_routed)

    def test_returns_unrouted_result_when_all_candidates_unavailable(self):
        plan = self.create_plan([
            self.first_agent.agent_id,
            self.second_agent.agent_id,
        ])

        self.agent_registry.unregister(self.first_agent.agent_id)
        self.agent_registry.unregister(self.second_agent.agent_id)

        route = self.router.route(plan)

        self.assertIsNone(route.agent_id)
        self.assertFalse(route.is_routed)

    def test_does_not_execute_selected_agent(self):
        plan = self.create_plan([self.first_agent.agent_id])

        self.router.route(plan)

        self.assertEqual(self.first_agent.run_calls, [])

    def test_does_not_change_task_lifecycle(self):
        original_status = self.task.status
        plan = self.create_plan([self.first_agent.agent_id])

        self.router.route(plan)

        self.assertIs(self.task.status, original_status)

    def test_does_not_mutate_agent_registry(self):
        plan = self.create_plan([
            self.first_agent.agent_id,
            self.second_agent.agent_id,
        ])
        original_agents = self.agent_registry.list_agents()

        self.router.route(plan)

        self.assertEqual(
            self.agent_registry.list_agents(),
            original_agents,
        )


if __name__ == "__main__":
    unittest.main()
