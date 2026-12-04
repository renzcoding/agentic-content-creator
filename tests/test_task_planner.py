"""Test task planning and Agent capability matching."""

import unittest
from dataclasses import FrozenInstanceError

from app.agents.base_agent import BaseAgent
from app.core.agent_registry import AgentRegistry
from app.tasks import (
    AgentCapability,
    AgentCapabilityAssignmentRegistry,
    AgentCapabilityRegistry,
    BusinessTask,
    TaskPlan,
    TaskPlanCandidate,
    TaskPlanner,
)


class StubAgent(BaseAgent):
    """Provide a lightweight Agent for planner tests."""

    def run(self, task: str) -> str:
        """Return a predictable response."""
        return task


class TestTaskPlanner(unittest.TestCase):
    """Test deterministic Agent candidate planning."""

    def setUp(self):
        """Create registries, Agents, capabilities, and planner."""
        self.agent_registry = AgentRegistry()
        self.capability_registry = AgentCapabilityRegistry()

        self.assignment_registry = AgentCapabilityAssignmentRegistry(
            self.agent_registry,
            self.capability_registry,
        )

        self.first_agent = StubAgent("Writer", "Content writing")
        self.second_agent = StubAgent("Researcher", "Content research")
        self.third_agent = StubAgent("Editor", "Content editing")

        for agent in (
            self.first_agent,
            self.second_agent,
            self.third_agent,
        ):
            self.agent_registry.register(agent)

        self.writing = AgentCapability("Content Writing")
        self.research = AgentCapability("Content Research")
        self.editing = AgentCapability("Content Editing")
        self.unassigned = AgentCapability("Unassigned Capability")

        for capability in (
            self.writing,
            self.research,
            self.editing,
            self.unassigned,
        ):
            self.capability_registry.register(capability)

        self.assignment_registry.assign(
            self.first_agent.agent_id,
            self.writing.capability_id,
        )
        self.assignment_registry.assign(
            self.first_agent.agent_id,
            self.research.capability_id,
        )
        self.assignment_registry.assign(
            self.second_agent.agent_id,
            self.writing.capability_id,
        )
        self.assignment_registry.assign(
            self.third_agent.agent_id,
            self.writing.capability_id,
        )
        self.assignment_registry.assign(
            self.third_agent.agent_id,
            self.research.capability_id,
        )
        self.assignment_registry.assign(
            self.third_agent.agent_id,
            self.editing.capability_id,
        )

        self.planner = TaskPlanner(
            self.agent_registry,
            self.capability_registry,
            self.assignment_registry,
        )
        self.task = BusinessTask("Create a content package")

    def test_returns_all_agents_matching_every_required_capability(self):
        plan = self.planner.plan(
            self.task,
            [
                self.writing.capability_id,
                self.research.capability_id,
            ],
        )

        self.assertEqual(
            [candidate.agent_id for candidate in plan.candidates],
            [
                self.first_agent.agent_id,
                self.third_agent.agent_id,
            ],
        )

    def test_preserves_agent_registration_order(self):
        plan = self.planner.plan(
            self.task,
            [self.writing.capability_id],
        )

        self.assertEqual(
            [candidate.agent_id for candidate in plan.candidates],
            [
                self.first_agent.agent_id,
                self.second_agent.agent_id,
                self.third_agent.agent_id,
            ],
        )

    def test_requires_all_capabilities_not_only_one(self):
        plan = self.planner.plan(
            self.task,
            [
                self.writing.capability_id,
                self.editing.capability_id,
            ],
        )

        self.assertEqual(
            [candidate.agent_id for candidate in plan.candidates],
            [self.third_agent.agent_id],
        )

    def test_preserves_required_capability_order(self):
        required_ids = (
            self.research.capability_id,
            self.writing.capability_id,
        )

        plan = self.planner.plan(self.task, required_ids)

        self.assertEqual(plan.required_capability_ids, required_ids)
        self.assertEqual(
            plan.candidates[0].matched_capability_ids,
            required_ids,
        )

    def test_returns_infeasible_plan_when_no_agent_matches(self):
        plan = self.planner.plan(
            self.task,
            [
                self.research.capability_id,
                self.unassigned.capability_id,
            ],
        )

        self.assertIsInstance(plan, TaskPlan)
        self.assertEqual(plan.candidates, ())
        self.assertFalse(plan.is_feasible)

    def test_returns_feasible_plan_when_candidates_exist(self):
        plan = self.planner.plan(
            self.task,
            [self.writing.capability_id],
        )

        self.assertTrue(plan.is_feasible)

    def test_plan_contains_task_identifier(self):
        plan = self.planner.plan(
            self.task,
            [self.writing.capability_id],
        )

        self.assertEqual(plan.task_id, self.task.task_id)

    def test_plan_does_not_change_task_lifecycle(self):
        original_status = self.task.status

        self.planner.plan(
            self.task,
            [self.writing.capability_id],
        )

        self.assertIs(self.task.status, original_status)

    def test_rejects_non_business_task(self):
        with self.assertRaises(TypeError):
            self.planner.plan(
                "not a task",
                [self.writing.capability_id],
            )

    def test_rejects_string_as_capability_iterable(self):
        with self.assertRaises(TypeError):
            self.planner.plan(
                self.task,
                self.writing.capability_id,
            )

    def test_rejects_non_iterable_capability_ids(self):
        with self.assertRaises(TypeError):
            self.planner.plan(self.task, 123)

    def test_rejects_empty_capability_collection(self):
        with self.assertRaises(ValueError):
            self.planner.plan(self.task, [])

    def test_rejects_empty_capability_id(self):
        with self.assertRaises(ValueError):
            self.planner.plan(self.task, ["  "])

    def test_rejects_non_string_capability_id(self):
        with self.assertRaises(TypeError):
            self.planner.plan(self.task, [123])

    def test_rejects_duplicate_capability_ids(self):
        capability_id = self.writing.capability_id

        with self.assertRaises(ValueError):
            self.planner.plan(
                self.task,
                [capability_id, capability_id],
            )

    def test_rejects_unknown_capability_id(self):
        with self.assertRaises(ValueError):
            self.planner.plan(self.task, ["unknown-capability"])

    def test_rejects_invalid_agent_registry_dependency(self):
        with self.assertRaises(TypeError):
            TaskPlanner(
                object(),
                self.capability_registry,
                self.assignment_registry,
            )

    def test_rejects_invalid_capability_registry_dependency(self):
        with self.assertRaises(TypeError):
            TaskPlanner(
                self.agent_registry,
                object(),
                self.assignment_registry,
            )

    def test_rejects_invalid_assignment_registry_dependency(self):
        with self.assertRaises(TypeError):
            TaskPlanner(
                self.agent_registry,
                self.capability_registry,
                object(),
            )

    def test_rejects_mismatched_agent_registry_dependency(self):
        with self.assertRaises(ValueError):
            TaskPlanner(
                AgentRegistry(),
                self.capability_registry,
                self.assignment_registry,
            )

    def test_rejects_mismatched_capability_registry_dependency(self):
        with self.assertRaises(ValueError):
            TaskPlanner(
                self.agent_registry,
                AgentCapabilityRegistry(),
                self.assignment_registry,
            )

    def test_task_plan_is_immutable(self):
        plan = self.planner.plan(
            self.task,
            [self.writing.capability_id],
        )

        with self.assertRaises(FrozenInstanceError):
            plan.task_id = "changed"

    def test_candidate_is_immutable(self):
        candidate = TaskPlanCandidate(
            agent_id=self.first_agent.agent_id,
            matched_capability_ids=(self.writing.capability_id,),
        )

        with self.assertRaises(FrozenInstanceError):
            candidate.agent_id = "changed"


    def test_task_plan_rejects_mutable_collections(self):
        with self.assertRaises(TypeError):
            TaskPlan(
                task_id=self.task.task_id,
                required_capability_ids=[self.writing.capability_id],
                candidates=(),
            )

        with self.assertRaises(TypeError):
            TaskPlan(
                task_id=self.task.task_id,
                required_capability_ids=(self.writing.capability_id,),
                candidates=[],
            )

    def test_candidate_rejects_mutable_capability_collection(self):
        with self.assertRaises(TypeError):
            TaskPlanCandidate(
                agent_id=self.first_agent.agent_id,
                matched_capability_ids=[self.writing.capability_id],
            )

    def test_task_plan_rejects_invalid_candidate_items(self):
        with self.assertRaises(TypeError):
            TaskPlan(
                task_id=self.task.task_id,
                required_capability_ids=(self.writing.capability_id,),
                candidates=("invalid",),
            )

    def test_plan_models_reject_duplicate_capability_ids(self):
        capability_ids = (
            self.writing.capability_id,
            self.writing.capability_id,
        )

        with self.assertRaises(ValueError):
            TaskPlan(
                task_id=self.task.task_id,
                required_capability_ids=capability_ids,
                candidates=(),
            )

        with self.assertRaises(ValueError):
            TaskPlanCandidate(
                agent_id=self.first_agent.agent_id,
                matched_capability_ids=capability_ids,
            )


if __name__ == "__main__":
    unittest.main()
