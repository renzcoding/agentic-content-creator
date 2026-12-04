"""Manage many-to-many assignments between Agents and capabilities."""

from app.core.agent_registry import AgentRegistry
from app.tasks.agent_capability_registry import AgentCapabilityRegistry


class AgentCapabilityAssignmentRegistry:
    """Manage business capability assignments between registered Agents."""

    def __init__(
        self,
        agent_registry: AgentRegistry,
        capability_registry: AgentCapabilityRegistry,
    ) -> None:
        """Initialize assignment storage with its source registries."""
        if not isinstance(agent_registry, AgentRegistry):
            raise TypeError("Agent registry must be an AgentRegistry.")

        if not isinstance(
            capability_registry,
            AgentCapabilityRegistry,
        ):
            raise TypeError(
                "Capability registry must be an AgentCapabilityRegistry."
            )

        self._agent_registry = agent_registry
        self._capability_registry = capability_registry

        self._agent_capabilities: dict[str, dict[str, None]] = {}
        self._capability_agents: dict[str, dict[str, None]] = {}

    @property
    def agent_registry(self) -> AgentRegistry:
        """Return the Agent registry used by this assignment registry."""
        return self._agent_registry

    @property
    def capability_registry(self) -> AgentCapabilityRegistry:
        """Return the capability registry used by this assignment registry."""
        return self._capability_registry

    @staticmethod
    def _validate_id(value: str, label: str) -> str:
        """Validate and normalize an entity identifier."""
        if not isinstance(value, str):
            raise TypeError(f"{label} must be a string.")

        normalized_value = value.strip()

        if not normalized_value:
            raise ValueError(f"{label} must not be empty.")

        return normalized_value

    def assign(self, agent_id: str, capability_id: str) -> None:
        """Assign a registered capability to a registered Agent."""
        normalized_agent_id = self._validate_id(agent_id, "Agent ID")
        normalized_capability_id = self._validate_id(
            capability_id,
            "Capability ID",
        )

        if self._agent_registry.get(normalized_agent_id) is None:
            raise ValueError(
                f"Agent ID '{normalized_agent_id}' is not registered."
            )

        if self._capability_registry.get(
            normalized_capability_id
        ) is None:
            raise ValueError(
                "Capability ID "
                f"'{normalized_capability_id}' is not registered."
            )

        agent_capabilities = self._agent_capabilities.setdefault(
            normalized_agent_id,
            {},
        )

        if normalized_capability_id in agent_capabilities:
            raise ValueError(
                "Capability is already assigned to this Agent."
            )

        agent_capabilities[normalized_capability_id] = None

        capability_agents = self._capability_agents.setdefault(
            normalized_capability_id,
            {},
        )
        capability_agents[normalized_agent_id] = None

    def unassign(self, agent_id: str, capability_id: str) -> bool:
        """Remove one assignment and report whether it existed."""
        normalized_agent_id = self._validate_id(agent_id, "Agent ID")
        normalized_capability_id = self._validate_id(
            capability_id,
            "Capability ID",
        )

        agent_capabilities = self._agent_capabilities.get(
            normalized_agent_id
        )

        if (
            agent_capabilities is None
            or normalized_capability_id not in agent_capabilities
        ):
            return False

        del agent_capabilities[normalized_capability_id]

        if not agent_capabilities:
            del self._agent_capabilities[normalized_agent_id]

        capability_agents = self._capability_agents[
            normalized_capability_id
        ]
        del capability_agents[normalized_agent_id]

        if not capability_agents:
            del self._capability_agents[normalized_capability_id]

        return True

    def get_capability_ids(self, agent_id: str) -> list[str]:
        """Return assigned capability IDs in assignment order."""
        normalized_agent_id = self._validate_id(agent_id, "Agent ID")

        return list(
            self._agent_capabilities.get(normalized_agent_id, {})
        )

    def get_agent_ids(self, capability_id: str) -> list[str]:
        """Return Agent IDs assigned to a capability in assignment order."""
        normalized_capability_id = self._validate_id(
            capability_id,
            "Capability ID",
        )

        return list(
            self._capability_agents.get(normalized_capability_id, {})
        )

    def unassign_all_for_agent(self, agent_id: str) -> int:
        """Remove all capability assignments for an Agent."""
        normalized_agent_id = self._validate_id(agent_id, "Agent ID")
        capability_ids = self.get_capability_ids(normalized_agent_id)

        for capability_id in capability_ids:
            self.unassign(normalized_agent_id, capability_id)

        return len(capability_ids)

    def unassign_all_for_capability(self, capability_id: str) -> int:
        """Remove all Agent assignments for a capability."""
        normalized_capability_id = self._validate_id(
            capability_id,
            "Capability ID",
        )
        agent_ids = self.get_agent_ids(normalized_capability_id)

        for agent_id in agent_ids:
            self.unassign(agent_id, normalized_capability_id)

        return len(agent_ids)
