import unittest
from uuid import uuid4

from app.core.agent_configuration_registry import AgentConfigurationRegistry
from app.services.llm.agent_model_configuration import AgentModelConfiguration


class TestAgentConfigurationRegistry(unittest.TestCase):
    """Test centralized Agent model configuration storage."""

    def setUp(self):
        """Create a fresh registry and configuration."""
        self.registry = AgentConfigurationRegistry()
        self.agent_id = str(uuid4())
        self.configuration = AgentModelConfiguration(
            preferred_model_id="ollama_qwen",
            selection_strategy="preferred",
        )

    def test_registers_agent_configuration(self):
        self.registry.register(self.agent_id, self.configuration)

        self.assertIs(
            self.registry.get(self.agent_id),
            self.configuration,
        )

    def test_registers_agent_without_model_configuration(self):
        self.registry.register(self.agent_id, None)

        self.assertIsNone(self.registry.get(self.agent_id))
        self.assertIn(self.agent_id, self.registry.list_configurations())

    def test_rejects_duplicate_agent_configuration(self):
        self.registry.register(self.agent_id, self.configuration)

        with self.assertRaises(ValueError):
            self.registry.register(self.agent_id, None)

    def test_updates_agent_configuration(self):
        self.registry.register(self.agent_id, None)

        self.registry.update(self.agent_id, self.configuration)

        self.assertIs(
            self.registry.get(self.agent_id),
            self.configuration,
        )

    def test_resets_agent_configuration_to_none(self):
        self.registry.register(self.agent_id, self.configuration)

        self.registry.update(self.agent_id, None)

        self.assertIsNone(self.registry.get(self.agent_id))

    def test_rejects_update_for_unknown_agent(self):
        with self.assertRaises(KeyError):
            self.registry.update(self.agent_id, self.configuration)

    def test_rejects_invalid_configuration(self):
        with self.assertRaises(TypeError):
            self.registry.register(self.agent_id, object())

    def test_unregisters_agent_configuration(self):
        self.registry.register(self.agent_id, self.configuration)

        removed = self.registry.unregister(self.agent_id)

        self.assertIs(removed, self.configuration)
        self.assertNotIn(self.agent_id, self.registry.list_configurations())

    def test_returns_none_when_unregistering_unknown_agent(self):
        self.assertIsNone(self.registry.unregister(self.agent_id))

    def test_returns_none_for_unknown_agent_lookup(self):
        self.assertIsNone(self.registry.get(self.agent_id))

    def test_lists_all_configurations(self):
        second_agent_id = str(uuid4())
        self.registry.register(self.agent_id, self.configuration)
        self.registry.register(second_agent_id, None)

        configurations = self.registry.list_configurations()

        self.assertEqual(
            configurations,
            {
                self.agent_id: self.configuration,
                second_agent_id: None,
            },
        )

    def test_list_configurations_returns_independent_copy(self):
        self.registry.register(self.agent_id, self.configuration)

        configurations = self.registry.list_configurations()
        configurations.clear()

        self.assertIs(
            self.registry.get(self.agent_id),
            self.configuration,
        )

    def test_rejects_non_string_agent_id(self):
        with self.assertRaises(TypeError):
            self.registry.get(None)

    def test_rejects_empty_agent_id(self):
        with self.assertRaises(ValueError):
            self.registry.get(" ")

    def test_normalizes_agent_id_whitespace(self):
        self.registry.register(self.agent_id, self.configuration)

        self.assertIs(
            self.registry.get(f"  {self.agent_id}  "),
            self.configuration,
        )


if __name__ == "__main__":
    unittest.main()
