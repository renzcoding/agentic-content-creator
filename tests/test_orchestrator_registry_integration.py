import unittest

from app.agents.base_agent import BaseAgent
from app.agents.orchestrator import AgentOrchestrator
from app.core.agent_registry import AgentRegistry
from app.services.agent_configuration import AgentConfigurationManager
from app.services.llm.agent_model_configuration import AgentModelConfiguration


class StubAgent(BaseAgent):
    """Provide a predictable Agent for integration testing."""

    def run(self, task: str) -> str:
        """Return a response for the supplied task."""
        return f"Processed: {task}"


class TestOrchestratorRegistryIntegration(unittest.TestCase):
    """Test Orchestrator integration with AgentRegistry."""

    def setUp(self):
        """Create a registry, orchestrator, and test Agent."""
        self.registry = AgentRegistry()
        self.orchestrator = AgentOrchestrator(registry=self.registry)
        self.agent = StubAgent("Test Agent", "Testing")

    def test_uses_injected_registry(self):
        """Verify that the injected registry is retained."""
        self.assertIs(self.orchestrator.registry, self.registry)

    def test_registers_agent_by_permanent_id(self):
        """Verify that Agent registration is delegated to the registry."""
        self.orchestrator.register_agent(self.agent)

        self.assertIs(
            self.registry.get(self.agent.agent_id),
            self.agent,
        )

    def test_preserves_legacy_agents_lookup(self):
        """Verify that the legacy name-keyed view remains available."""
        self.orchestrator.register_agent(self.agent)

        self.assertIs(
            self.orchestrator.agents["test agent"],
            self.agent,
        )

    def test_rejects_duplicate_agent_names(self):
        """Verify that legacy registration rejects duplicate names."""
        self.orchestrator.register_agent(self.agent)
        duplicate = StubAgent("test agent", "Another role")

        with self.assertRaises(ValueError):
            self.orchestrator.register_agent(duplicate)

    def test_executes_agent_through_registry(self):
        """Verify that task execution resolves the Agent through the registry."""
        self.orchestrator.register_agent(self.agent)

        result = self.orchestrator.execute(
            " TEST AGENT ",
            "Run integration test",
        )

        self.assertEqual(result, "Processed: Run integration test")

    def test_lists_agents_from_registry(self):
        """Verify that the legacy list format remains unchanged."""
        self.orchestrator.register_agent(self.agent)

        self.assertEqual(
            self.orchestrator.list_agents(),
            [{"name": "Test Agent", "role": "Testing"}],
        )

    def test_uses_configuration_manager_registry(self):
        """Verify that the Manager registry is used when no registry is supplied."""
        manager = AgentConfigurationManager()

        orchestrator = AgentOrchestrator(
            configuration_manager=manager,
        )

        self.assertIs(orchestrator.registry, manager.agent_registry)

    def test_accepts_matching_registry_and_configuration_manager(self):
        """Verify that matching registry dependencies are accepted."""
        manager = AgentConfigurationManager()
        orchestrator = AgentOrchestrator(
            registry=manager.agent_registry,
            configuration_manager=manager,
        )

        self.assertIs(orchestrator.registry, manager.agent_registry)

    def test_rejects_invalid_configuration_manager(self):
        """Verify that invalid configuration managers are rejected."""
        with self.assertRaises(TypeError):
            AgentOrchestrator(configuration_manager=object())

    def test_rejects_different_registry_and_manager_registry(self):
        """Verify that conflicting registry instances are rejected."""
        manager = AgentConfigurationManager()

        with self.assertRaises(ValueError):
            AgentOrchestrator(
                registry=AgentRegistry(),
                configuration_manager=manager,
            )

    def test_registers_agent_configuration_through_manager(self):
        """Verify that Agent registration synchronizes its initial configuration."""
        manager = AgentConfigurationManager()
        orchestrator = AgentOrchestrator(
            configuration_manager=manager,
        )
        configuration = AgentModelConfiguration(
            preferred_model_id="ollama_qwen",
            selection_strategy="preferred",
        )
        self.agent._update_model_configuration(configuration)

        orchestrator.register_agent(self.agent)

        self.assertIs(
            manager.agent_registry.get(self.agent.agent_id),
            self.agent,
        )
        self.assertIs(
            manager.get_configuration(self.agent.agent_id),
            configuration,
        )

    def test_preserves_agent_execution_with_configuration_manager(self):
        """Verify that Manager integration does not change task execution."""
        manager = AgentConfigurationManager()
        orchestrator = AgentOrchestrator(
            configuration_manager=manager,
        )
        orchestrator.register_agent(self.agent)

        result = orchestrator.execute(
            "Test Agent",
            "Run managed task",
        )

        self.assertEqual(result, "Processed: Run managed task")


if __name__ == "__main__":
    unittest.main()
