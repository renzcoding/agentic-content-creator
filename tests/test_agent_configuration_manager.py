import unittest
from unittest.mock import Mock
from uuid import uuid4

from app.agents.base_agent import BaseAgent
from app.core.agent_configuration_registry import AgentConfigurationRegistry
from app.core.agent_registry import AgentRegistry
from app.services.agent_configuration import AgentConfigurationManager
from app.services.llm.agent_model_configuration import AgentModelConfiguration


class StubAgent(BaseAgent):
    """Provide a lightweight Agent for configuration management tests."""

    def run(self, task: str) -> str:
        """Return a predictable response for the supplied task."""
        return f"Processed: {task}"


class TestAgentConfigurationManager(unittest.TestCase):
    """Test centralized Agent model configuration management."""

    def setUp(self):
        """Create a fresh manager and test configuration."""
        self.manager = AgentConfigurationManager()
        self.agent = StubAgent("Test Agent", "Testing")
        self.configuration = AgentModelConfiguration(
            preferred_model_id="ollama_qwen",
            selection_strategy="preferred",
        )

    def test_initializes_default_registries(self):
        self.assertIsInstance(self.manager.agent_registry, AgentRegistry)
        self.assertIsInstance(
            self.manager.configuration_registry,
            AgentConfigurationRegistry,
        )

    def test_accepts_injected_registries(self):
        agent_registry = AgentRegistry()
        configuration_registry = AgentConfigurationRegistry()

        manager = AgentConfigurationManager(
            agent_registry=agent_registry,
            configuration_registry=configuration_registry,
        )

        self.assertIs(manager.agent_registry, agent_registry)
        self.assertIs(manager.configuration_registry, configuration_registry)

    def test_rejects_invalid_agent_registry(self):
        with self.assertRaises(TypeError):
            AgentConfigurationManager(agent_registry=object())

    def test_rejects_invalid_configuration_registry(self):
        with self.assertRaises(TypeError):
            AgentConfigurationManager(configuration_registry=object())

    def test_registers_agent_and_initial_configuration(self):
        self.agent._update_model_configuration(self.configuration)

        self.manager.register_agent(self.agent)

        self.assertIs(
            self.manager.agent_registry.get(self.agent.agent_id),
            self.agent,
        )
        self.assertIs(
            self.manager.configuration_registry.get(self.agent.agent_id),
            self.configuration,
        )

    def test_registers_agent_without_initial_configuration(self):
        self.manager.register_agent(self.agent)

        self.assertIs(
            self.manager.agent_registry.get(self.agent.agent_id),
            self.agent,
        )
        self.assertIn(
            self.agent.agent_id,
            self.manager.configuration_registry.list_configurations(),
        )
        self.assertIsNone(
            self.manager.configuration_registry.get(self.agent.agent_id)
        )

    def test_rejects_non_agent_registration(self):
        with self.assertRaises(TypeError):
            self.manager.register_agent(object())

    def test_rejects_duplicate_agent_registration(self):
        self.manager.register_agent(self.agent)

        with self.assertRaises(ValueError):
            self.manager.register_agent(self.agent)

    def test_rolls_back_agent_registration_when_configuration_registration_fails(self):
        self.manager.configuration_registry.register = Mock(
            side_effect=RuntimeError("Configuration registration failed.")
        )

        with self.assertRaises(RuntimeError):
            self.manager.register_agent(self.agent)

        self.assertIsNone(
            self.manager.agent_registry.get(self.agent.agent_id)
        )

    def test_gets_registered_agent_configuration(self):
        self.agent._update_model_configuration(self.configuration)
        self.manager.register_agent(self.agent)

        result = self.manager.get_configuration(self.agent.agent_id)

        self.assertIs(result, self.configuration)

    def test_rejects_configuration_lookup_for_unknown_agent(self):
        with self.assertRaises(KeyError):
            self.manager.get_configuration(str(uuid4()))

    def test_updates_central_and_runtime_configuration(self):
        self.manager.register_agent(self.agent)

        self.manager.update_configuration(
            self.agent.agent_id,
            self.configuration,
        )

        self.assertIs(
            self.manager.configuration_registry.get(self.agent.agent_id),
            self.configuration,
        )
        self.assertIs(self.agent.model_configuration, self.configuration)

    def test_resets_central_and_runtime_configuration(self):
        self.agent._update_model_configuration(self.configuration)
        self.manager.register_agent(self.agent)

        self.manager.reset_configuration(self.agent.agent_id)

        self.assertIsNone(
            self.manager.configuration_registry.get(self.agent.agent_id)
        )
        self.assertIsNone(self.agent.model_configuration)

    def test_rejects_invalid_configuration_update(self):
        self.manager.register_agent(self.agent)

        with self.assertRaises(TypeError):
            self.manager.update_configuration(
                self.agent.agent_id,
                object(),
            )

    def test_rejects_update_for_unknown_agent(self):
        with self.assertRaises(KeyError):
            self.manager.update_configuration(
                str(uuid4()),
                self.configuration,
            )

    def test_unregisters_agent_and_configuration(self):
        self.manager.register_agent(self.agent)

        removed = self.manager.unregister_agent(self.agent.agent_id)

        self.assertIs(removed, self.agent)
        self.assertIsNone(
            self.manager.agent_registry.get(self.agent.agent_id)
        )
        self.assertNotIn(
            self.agent.agent_id,
            self.manager.configuration_registry.list_configurations(),
        )

    def test_returns_none_when_unregistering_unknown_agent(self):
        self.assertIsNone(self.manager.unregister_agent(str(uuid4())))


if __name__ == "__main__":
    unittest.main()
