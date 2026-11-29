from app.agents.base_agent import BaseAgent
from app.core.agent_registry import AgentRegistry
from app.services.agent_configuration import AgentConfigurationManager


class AgentOrchestrator:
    """Coordinate Agent registration and task execution."""

    def __init__(
        self,
        registry: AgentRegistry | None = None,
        configuration_manager: AgentConfigurationManager | None = None,
    ) -> None:
        """Initialize the Orchestrator with optional configuration management."""
        if registry is not None and not isinstance(registry, AgentRegistry):
            raise TypeError("Registry must be an AgentRegistry instance.")

        if configuration_manager is not None and not isinstance(
            configuration_manager,
            AgentConfigurationManager,
        ):
            raise TypeError(
                "Configuration manager must be an "
                "AgentConfigurationManager instance."
            )

        if configuration_manager is not None:
            if (
                registry is not None
                and registry is not configuration_manager.agent_registry
            ):
                raise ValueError(
                    "Registry must match the Configuration Manager's "
                    "Agent registry."
                )

            self.registry = configuration_manager.agent_registry
        else:
            self.registry = registry if registry is not None else AgentRegistry()

        self.configuration_manager = configuration_manager

    @property
    def agents(self) -> dict[str, BaseAgent]:
        """Provide a legacy name-keyed view of registered Agents."""
        return {
            agent.name.strip().lower(): agent
            for agent in self.registry.list_agents()
        }

    def register_agent(self, agent: BaseAgent) -> None:
        """Register an Agent and optionally synchronize its configuration."""
        if not isinstance(agent, BaseAgent):
            raise TypeError("Only BaseAgent instances can be registered.")

        existing_agent = self.registry.get_by_name(agent.name)

        if existing_agent is not None:
            raise ValueError(
                f"Agent '{agent.name}' is already registered."
            )

        if self.configuration_manager is not None:
            self.configuration_manager.register_agent(agent)
        else:
            self.registry.register(agent)

    def list_agents(self) -> list[dict[str, str]]:
        """Return the names and roles of all registered Agents."""
        return [
            {
                "name": agent.name,
                "role": agent.role,
            }
            for agent in self.registry.list_agents()
        ]

    def execute(self, agent_name: str, task: str) -> str:
        """Find an Agent through the registry and execute its task."""
        if not isinstance(agent_name, str):
            raise TypeError("Agent name must be a string.")

        if not isinstance(task, str):
            raise TypeError("Task must be a string.")

        normalized_name = agent_name.strip()

        if not normalized_name:
            raise ValueError("Agent name must not be empty.")

        if not task.strip():
            raise ValueError("Task must not be empty.")

        agent = self.registry.get_by_name(normalized_name)

        if agent is None:
            raise ValueError(
                f"Agent '{agent_name}' is not registered."
            )

        return agent.run(task)
