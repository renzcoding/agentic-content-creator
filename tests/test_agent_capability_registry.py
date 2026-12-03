"""Test AgentCapabilityRegistry behavior."""

import unittest

from app.tasks.agent_capability import AgentCapability
from app.tasks.agent_capability_registry import AgentCapabilityRegistry


class TestAgentCapabilityRegistry(unittest.TestCase):
    """Test capability registration, lookup, and removal."""

    def setUp(self) -> None:
        """Create a registry and sample capability."""
        self.registry = AgentCapabilityRegistry()
        self.capability = AgentCapability("Content Writing")

    def test_registers_capability(self):
        self.registry.register(self.capability)

        self.assertIs(
            self.registry.get(self.capability.capability_id),
            self.capability,
        )

    def test_rejects_non_agent_capability(self):
        with self.assertRaises(TypeError):
            self.registry.register("not a capability")

    def test_rejects_duplicate_capability_id(self):
        self.registry.register(self.capability)
        duplicate = AgentCapability(
            "Another Capability",
            capability_id=self.capability.capability_id,
        )

        with self.assertRaises(ValueError):
            self.registry.register(duplicate)

    def test_get_returns_none_for_unknown_id(self):
        self.assertIsNone(
            self.registry.get(
                "00000000-0000-4000-8000-000000000000"
            )
        )

    def test_get_normalizes_capability_id(self):
        self.registry.register(self.capability)

        self.assertIs(
            self.registry.get(
                f" {self.capability.capability_id} "
            ),
            self.capability,
        )

    def test_get_rejects_non_string_id(self):
        with self.assertRaises(TypeError):
            self.registry.get(None)

    def test_get_rejects_empty_id(self):
        with self.assertRaises(ValueError):
            self.registry.get(" ")

    def test_get_by_identifier_returns_capability(self):
        self.registry.register(self.capability)

        self.assertIs(
            self.registry.get_by_identifier("content_writing"),
            self.capability,
        )

    def test_get_by_identifier_normalizes_whitespace(self):
        self.registry.register(self.capability)

        self.assertIs(
            self.registry.get_by_identifier(" content_writing "),
            self.capability,
        )

    def test_get_by_identifier_returns_none_when_unknown(self):
        self.assertIsNone(
            self.registry.get_by_identifier("unknown_capability")
        )

    def test_get_by_identifier_rejects_non_string(self):
        with self.assertRaises(TypeError):
            self.registry.get_by_identifier(None)

    def test_get_by_identifier_rejects_empty_identifier(self):
        with self.assertRaises(ValueError):
            self.registry.get_by_identifier(" ")

    def test_get_by_identifier_rejects_ambiguous_matches(self):
        first = AgentCapability("Content Writing")
        second = AgentCapability(
            "Content Writing",
            description="Another capability",
        )
        self.registry.register(first)
        self.registry.register(second)

        with self.assertRaises(ValueError):
            self.registry.get_by_identifier("content_writing")

    def test_unregister_returns_capability(self):
        self.registry.register(self.capability)

        removed = self.registry.unregister(
            self.capability.capability_id
        )

        self.assertIs(removed, self.capability)
        self.assertIsNone(
            self.registry.get(self.capability.capability_id)
        )

    def test_unregister_unknown_id_returns_none(self):
        self.assertIsNone(
            self.registry.unregister(
                "00000000-0000-4000-8000-000000000000"
            )
        )

    def test_list_capabilities_returns_registration_order(self):
        second = AgentCapability("Content Research")
        self.registry.register(self.capability)
        self.registry.register(second)

        self.assertEqual(
            self.registry.list_capabilities(),
            [self.capability, second],
        )

    def test_list_capabilities_returns_new_list(self):
        self.registry.register(self.capability)

        capabilities = self.registry.list_capabilities()
        capabilities.clear()

        self.assertIs(
            self.registry.get(self.capability.capability_id),
            self.capability,
        )


if __name__ == "__main__":
    unittest.main()
