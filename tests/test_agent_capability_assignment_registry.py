"""Test Agent-to-capability assignment management."""

import unittest
from uuid import uuid4

from app.agents.base_agent import BaseAgent
from app.core.agent_registry import AgentRegistry
from app.tasks.agent_capability import AgentCapability
from app.tasks.agent_capability_assignment_registry import (
    AgentCapabilityAssignmentRegistry,
)
from app.tasks.agent_capability_registry import AgentCapabilityRegistry


class StubAgent(BaseAgent):
    """Provide a lightweight Agent for assignment tests."""

    def run(self, task: str) -> str:
        """Return a predictable response."""
        return task


class TestAgentCapabilityAssignmentRegistry(unittest.TestCase):
    """Test many-to-many Agent capability assignments."""

    def setUp(self):
        """Create registries and register sample entities."""
        self.agent_registry = AgentRegistry()
        self.capability_registry = AgentCapabilityRegistry()

        self.agent = StubAgent("Writer", "Content creation")
        self.second_agent = StubAgent("Researcher", "Research")

        self.capability = AgentCapability("Content Writing")
        self.second_capability = AgentCapability("Content Research")

        self.agent_registry.register(self.agent)
        self.agent_registry.register(self.second_agent)

        self.capability_registry.register(self.capability)
        self.capability_registry.register(self.second_capability)

        self.registry = AgentCapabilityAssignmentRegistry(
            self.agent_registry,
            self.capability_registry,
        )

    def test_initializes_with_valid_registries(self):
        self.assertEqual(
            self.registry.get_capability_ids(self.agent.agent_id),
            [],
        )

    def test_rejects_invalid_agent_registry(self):
        with self.assertRaises(TypeError):
            AgentCapabilityAssignmentRegistry(
                object(),
                self.capability_registry,
            )

    def test_rejects_invalid_capability_registry(self):
        with self.assertRaises(TypeError):
            AgentCapabilityAssignmentRegistry(
                self.agent_registry,
                object(),
            )

    def test_assigns_capability_to_agent(self):
        self.registry.assign(
            self.agent.agent_id,
            self.capability.capability_id,
        )

        self.assertEqual(
            self.registry.get_capability_ids(self.agent.agent_id),
            [self.capability.capability_id],
        )

    def test_assignment_is_retrievable_from_both_directions(self):
        self.registry.assign(
            self.agent.agent_id,
            self.capability.capability_id,
        )

        self.assertEqual(
            self.registry.get_capability_ids(self.agent.agent_id),
            [self.capability.capability_id],
        )
        self.assertEqual(
            self.registry.get_agent_ids(self.capability.capability_id),
            [self.agent.agent_id],
        )

    def test_supports_multiple_capabilities_per_agent(self):
        self.registry.assign(
            self.agent.agent_id,
            self.capability.capability_id,
        )
        self.registry.assign(
            self.agent.agent_id,
            self.second_capability.capability_id,
        )

        self.assertEqual(
            self.registry.get_capability_ids(self.agent.agent_id),
            [
                self.capability.capability_id,
                self.second_capability.capability_id,
            ],
        )

    def test_supports_multiple_agents_per_capability(self):
        self.registry.assign(
            self.agent.agent_id,
            self.capability.capability_id,
        )
        self.registry.assign(
            self.second_agent.agent_id,
            self.capability.capability_id,
        )

        self.assertEqual(
            self.registry.get_agent_ids(self.capability.capability_id),
            [self.agent.agent_id, self.second_agent.agent_id],
        )

    def test_rejects_duplicate_assignment(self):
        self.registry.assign(
            self.agent.agent_id,
            self.capability.capability_id,
        )

        with self.assertRaises(ValueError):
            self.registry.assign(
                self.agent.agent_id,
                self.capability.capability_id,
            )

    def test_rejects_unregistered_agent(self):
        with self.assertRaises(ValueError):
            self.registry.assign(
                str(uuid4()),
                self.capability.capability_id,
            )

    def test_rejects_unregistered_capability(self):
        with self.assertRaises(ValueError):
            self.registry.assign(
                self.agent.agent_id,
                str(uuid4()),
            )

    def test_rejects_non_string_agent_id(self):
        with self.assertRaises(TypeError):
            self.registry.assign(
                None,
                self.capability.capability_id,
            )

    def test_rejects_empty_capability_id(self):
        with self.assertRaises(ValueError):
            self.registry.assign(self.agent.agent_id, " ")

    def test_normalizes_assignment_ids(self):
        self.registry.assign(
            f" {self.agent.agent_id} ",
            f" {self.capability.capability_id} ",
        )

        self.assertEqual(
            self.registry.get_capability_ids(self.agent.agent_id),
            [self.capability.capability_id],
        )

    def test_unassigns_existing_assignment(self):
        self.registry.assign(
            self.agent.agent_id,
            self.capability.capability_id,
        )

        removed = self.registry.unassign(
            self.agent.agent_id,
            self.capability.capability_id,
        )

        self.assertTrue(removed)
        self.assertEqual(
            self.registry.get_capability_ids(self.agent.agent_id),
            [],
        )
        self.assertEqual(
            self.registry.get_agent_ids(self.capability.capability_id),
            [],
        )

    def test_unassign_returns_false_for_unknown_assignment(self):
        self.assertFalse(
            self.registry.unassign(
                self.agent.agent_id,
                self.capability.capability_id,
            )
        )

    def test_unassign_all_for_agent(self):
        self.registry.assign(
            self.agent.agent_id,
            self.capability.capability_id,
        )
        self.registry.assign(
            self.agent.agent_id,
            self.second_capability.capability_id,
        )

        removed_count = self.registry.unassign_all_for_agent(
            self.agent.agent_id
        )

        self.assertEqual(removed_count, 2)
        self.assertEqual(
            self.registry.get_capability_ids(self.agent.agent_id),
            [],
        )
        self.assertEqual(
            self.registry.get_agent_ids(self.capability.capability_id),
            [],
        )
        self.assertEqual(
            self.registry.get_agent_ids(
                self.second_capability.capability_id
            ),
            [],
        )

    def test_unassign_all_for_capability(self):
        self.registry.assign(
            self.agent.agent_id,
            self.capability.capability_id,
        )
        self.registry.assign(
            self.second_agent.agent_id,
            self.capability.capability_id,
        )

        removed_count = self.registry.unassign_all_for_capability(
            self.capability.capability_id
        )

        self.assertEqual(removed_count, 2)
        self.assertEqual(
            self.registry.get_agent_ids(self.capability.capability_id),
            [],
        )
        self.assertEqual(
            self.registry.get_capability_ids(self.agent.agent_id),
            [],
        )
        self.assertEqual(
            self.registry.get_capability_ids(self.second_agent.agent_id),
            [],
        )

    def test_cleanup_returns_zero_when_no_assignments_exist(self):
        self.assertEqual(
            self.registry.unassign_all_for_agent(self.agent.agent_id),
            0,
        )
        self.assertEqual(
            self.registry.unassign_all_for_capability(
                self.capability.capability_id
            ),
            0,
        )

    def test_get_methods_return_new_lists(self):
        self.registry.assign(
            self.agent.agent_id,
            self.capability.capability_id,
        )

        capability_ids = self.registry.get_capability_ids(
            self.agent.agent_id
        )
        agent_ids = self.registry.get_agent_ids(
            self.capability.capability_id
        )

        capability_ids.clear()
        agent_ids.clear()

        self.assertEqual(
            self.registry.get_capability_ids(self.agent.agent_id),
            [self.capability.capability_id],
        )
        self.assertEqual(
            self.registry.get_agent_ids(self.capability.capability_id),
            [self.agent.agent_id],
        )


    def test_cleans_assignments_after_agent_is_unregistered(self):
        self.registry.assign(
            self.agent.agent_id,
            self.capability.capability_id,
        )

        self.agent_registry.unregister(self.agent.agent_id)

        removed_count = self.registry.unassign_all_for_agent(
            self.agent.agent_id
        )

        self.assertEqual(removed_count, 1)
        self.assertEqual(
            self.registry.get_agent_ids(self.capability.capability_id),
            [],
        )

    def test_cleans_assignments_after_capability_is_unregistered(self):
        self.registry.assign(
            self.agent.agent_id,
            self.capability.capability_id,
        )

        self.capability_registry.unregister(
            self.capability.capability_id
        )

        removed_count = self.registry.unassign_all_for_capability(
            self.capability.capability_id
        )

        self.assertEqual(removed_count, 1)
        self.assertEqual(
            self.registry.get_capability_ids(self.agent.agent_id),
            [],
        )


if __name__ == "__main__":
    unittest.main()
