"""Provide centralized AgentCapability registration."""

from app.tasks.agent_capability import AgentCapability


class AgentCapabilityRegistry:
    """Register, retrieve, and remove AgentCapability entities."""

    def __init__(self) -> None:
        """Initialize an empty capability registry."""
        self._capabilities: dict[str, AgentCapability] = {}

    def register(self, capability: AgentCapability) -> None:
        """Register an AgentCapability by its permanent identifier."""
        if not isinstance(capability, AgentCapability):
            raise TypeError(
                "Only AgentCapability instances can be registered."
            )

        capability_id = capability.capability_id

        if capability_id in self._capabilities:
            raise ValueError(
                f"Capability ID '{capability_id}' is already registered."
            )

        self._capabilities[capability_id] = capability

    @staticmethod
    def _validate_capability_id(capability_id: str) -> str:
        """Validate and normalize a capability identifier."""
        if not isinstance(capability_id, str):
            raise TypeError("Capability ID must be a string.")

        normalized_id = capability_id.strip()

        if not normalized_id:
            raise ValueError("Capability ID must not be empty.")

        return normalized_id

    @staticmethod
    def _validate_identifier(identifier: str) -> str:
        """Validate and normalize a capability identifier name."""
        if not isinstance(identifier, str):
            raise TypeError("Capability identifier must be a string.")

        normalized_identifier = identifier.strip()

        if not normalized_identifier:
            raise ValueError(
                "Capability identifier must not be empty."
            )

        return normalized_identifier

    def get(self, capability_id: str) -> AgentCapability | None:
        """Retrieve a capability by its permanent identifier."""
        normalized_id = self._validate_capability_id(capability_id)
        return self._capabilities.get(normalized_id)

    def get_by_identifier(
        self,
        identifier: str,
    ) -> AgentCapability | None:
        """Retrieve a capability by its derived identifier."""
        normalized_identifier = self._validate_identifier(identifier)

        matches = [
            capability
            for capability in self._capabilities.values()
            if capability.identifier == normalized_identifier
        ]

        if len(matches) > 1:
            raise ValueError(
                f"Capability identifier '{normalized_identifier}' "
                "is ambiguous."
            )

        return matches[0] if matches else None

    def unregister(self, capability_id: str) -> AgentCapability | None:
        """Remove and return a capability by its permanent identifier."""
        normalized_id = self._validate_capability_id(capability_id)
        return self._capabilities.pop(normalized_id, None)

    def list_capabilities(self) -> list[AgentCapability]:
        """Return registered capabilities in insertion order."""
        return list(self._capabilities.values())
