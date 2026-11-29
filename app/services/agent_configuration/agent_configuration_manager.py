from app.agents.base_agent import BaseAgent
from app.core.agent_configuration_registry import AgentConfigurationRegistry
from app.core.agent_registry import AgentRegistry
from app.services.llm.agent_model_configuration import AgentModelConfiguration


class AgentConfigurationManager:
    """Coordinate Agent registration and model configuration management."""

    def __init__(
        self,
        agent_registry: AgentRegistry | None = None,
        configuration_registry: AgentConfigurationRegistry | None = None,
    ) -> None:
        """Initialize the manager with injectable registries."""
        if agent_registry is not None and not isinstance(
            agent_registry,
            AgentRegistry,
        ):
            raise TypeError("Agent registry must be an AgentRegistry instance.")

        if configuration_registry is not None and not isinstance(
            configuration_registry,
            AgentConfigurationRegistry,
        ):
            raise TypeError(
                "Configuration registry must be an "
                "AgentConfigurationRegistry instance."
            )

        self.agent_registry = (
            agent_registry if agent_registry is not None else AgentRegistry()
        )
        self.configuration_registry = (
            configuration_registry
            if configuration_registry is not None
            else AgentConfigurationRegistry()
        )

    def register_agent(self, agent: BaseAgent) -> None:
        """Register an Agent and synchronize its initial configuration."""
        if not isinstance(agent, BaseAgent):
            raise TypeError("Only BaseAgent instances can be registered.")

        self.agent_registry.register(agent)

        try:
            self.configuration_registry.register(
                agent.agent_id,
                agent.model_configuration,
            )
        except Exception:
            self.agent_registry.unregister(agent.agent_id)
            raise

    def get_configuration(
        self,
        agent_id: str,
    ) -> AgentModelConfiguration | None:
        """Retrieve configuration for an existing Agent."""
        agent = self.agent_registry.get(agent_id)

        if agent is None:
            raise KeyError(f"Agent '{agent_id}' is not registered.")

        return self.configuration_registry.get(agent.agent_id)

    def update_configuration(
        self,
        agent_id: str,
        configuration: AgentModelConfiguration | None,
    ) -> None:
        """Update centralized and runtime Agent model configuration."""
        if configuration is not None and not isinstance(
            configuration,
            AgentModelConfiguration,
        ):
            raise TypeError(
                "Configuration must be an AgentModelConfiguration or None."
            )

        agent = self.agent_registry.get(agent_id)

        if agent is None:
            raise KeyError(f"Agent '{agent_id}' is not registered.")

        self.configuration_registry.update(
            agent.agent_id,
            configuration,
        )
        agent._update_model_configuration(configuration)

    def reset_configuration(self, agent_id: str) -> None:
        """Reset an Agent's model configuration to None."""
        self.update_configuration(agent_id, None)

    def unregister_agent(self, agent_id: str) -> BaseAgent | None:
        """Unregister an Agent and remove its centralized configuration."""
        agent = self.agent_registry.unregister(agent_id)

        if agent is not None:
            self.configuration_registry.unregister(agent.agent_id)

        return agent
