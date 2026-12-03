import re
from uuid import UUID, uuid4


class AgentCapability:
    """Define a reusable work capability that an Agent can provide."""

    def __init__(
        self,
        name: str,
        description: str = "",
        capability_id: str | None = None,
    ) -> None:
        """Initialize a capability with a permanent UUID v4 identity."""

        if not isinstance(name, str):
            raise TypeError("Capability name must be a string.")

        normalized_name = name.strip()

        if not normalized_name:
            raise ValueError("Capability name must not be empty.")

        if not isinstance(description, str):
            raise TypeError("Capability description must be a string.")

        if capability_id is not None and not isinstance(capability_id, str):
            raise TypeError("Capability ID must be a string or None.")

        try:
            parsed_id = (
                UUID(capability_id)
                if capability_id is not None
                else uuid4()
            )
        except ValueError as error:
            raise ValueError("Capability ID must be a valid UUID.") from error

        if parsed_id.version != 4:
            raise ValueError("Capability ID must be a valid UUID version 4.")

        self.name = normalized_name
        self.description = description.strip()
        self._capability_id = str(parsed_id)

    @property
    def capability_id(self) -> str:
        """Return the permanent, read-only capability identifier."""
        return self._capability_id

    @property
    def identifier(self) -> str:
        """Return a normalized identifier derived from the capability name."""
        normalized = re.sub(r"[^a-z0-9]+", "_", self.name.lower())
        return normalized.strip("_")
