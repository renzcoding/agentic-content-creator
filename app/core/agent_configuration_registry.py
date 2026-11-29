from app.services.llm.agent_model_configuration import AgentModelConfiguration


class AgentConfigurationRegistry:
    """Manage Agent-specific model configuration storage."""

    def __init__(self) -> None:
        """Initialize an empty Agent configuration registry."""
        self._configurations: dict[
            str,
            AgentModelConfiguration | None,
        ] = {}

    @staticmethod
    def _validate_agent_id(agent_id: str) -> str:
        """Validate and normalize an Agent identifier."""
        if not isinstance(agent_id, str):
            raise TypeError("Agent ID must be a string.")

        normalized_id = agent_id.strip()
        if not normalized_id:
            raise ValueError("Agent ID must not be empty.")

        return normalized_id

    @staticmethod
    def _validate_configuration(
        configuration: AgentModelConfiguration | None,
    ) -> None:
        """Validate an optional Agent model configuration."""
        if configuration is not None and not isinstance(
            configuration,
            AgentModelConfiguration,
        ):
            raise TypeError(
                "Configuration must be an AgentModelConfiguration or None."
            )

    def register(
        self,
        agent_id: str,
        configuration: AgentModelConfiguration | None,
    ) -> None:
        """Register an Agent's initial model configuration."""
        normalized_id = self._validate_agent_id(agent_id)
        self._validate_configuration(configuration)

        if normalized_id in self._configurations:
            raise ValueError(
                f"Configuration for Agent '{normalized_id}' is already registered."
            )

        self._configurations[normalized_id] = configuration

    def get(
        self,
        agent_id: str,
    ) -> AgentModelConfiguration | None:
        """Retrieve an Agent's model configuration."""
        normalized_id = self._validate_agent_id(agent_id)
        return self._configurations.get(normalized_id)

    def update(
        self,
        agent_id: str,
        configuration: AgentModelConfiguration | None,
    ) -> None:
        """Update an existing Agent's model configuration."""
        normalized_id = self._validate_agent_id(agent_id)
        self._validate_configuration(configuration)

        if normalized_id not in self._configurations:
            raise KeyError(
                f"Configuration for Agent '{normalized_id}' is not registered."
            )

        self._configurations[normalized_id] = configuration

    def unregister(
        self,
        agent_id: str,
    ) -> AgentModelConfiguration | None:
        """Remove and return an Agent's model configuration."""
        normalized_id = self._validate_agent_id(agent_id)

        if normalized_id not in self._configurations:
            return None

        return self._configurations.pop(normalized_id)

    def list_configurations(
        self,
    ) -> dict[str, AgentModelConfiguration | None]:
        """Return a copy of all registered Agent configurations."""
        return self._configurations.copy()
