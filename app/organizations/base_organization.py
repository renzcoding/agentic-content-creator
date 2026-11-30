"""Provide the base Organization entity."""

from uuid import UUID, uuid4


class BaseOrganization:
    """Represent an independent organizational tenant."""

    def __init__(
        self,
        name: str,
        description: str = "",
        organization_id: str | None = None,
        ceo_agent_id: str | None = None,
    ) -> None:
        """Initialize an Organization with a permanent identifier."""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Organization name must be a non-empty string.")

        if not isinstance(description, str):
            raise TypeError("Organization description must be a string.")

        if organization_id is None:
            organization_id = str(uuid4())
        elif not isinstance(organization_id, str) or not organization_id.strip():
            raise ValueError("Organization ID must be a non-empty string.")

        organization_id = self._validate_uuid(
            organization_id,
            "Organization ID",
        )

        if ceo_agent_id is not None:
            ceo_agent_id = self._validate_uuid(
                ceo_agent_id,
                "CEO Agent ID",
            )

        self._organization_id = organization_id
        self._name = name.strip()
        self._description = description.strip()
        self._ceo_agent_id = ceo_agent_id

    @staticmethod
    def _validate_uuid(value: str, label: str) -> str:
        """Validate and normalize a UUID v4 identifier."""
        try:
            parsed_uuid = UUID(value)
        except (ValueError, AttributeError, TypeError) as exc:
            raise ValueError(f"{label} must be a valid UUID v4.") from exc

        if parsed_uuid.version != 4:
            raise ValueError(f"{label} must be a valid UUID v4.")

        return str(parsed_uuid)

    @property
    def organization_id(self) -> str:
        """Return the permanent Organization identifier."""
        return self._organization_id

    @property
    def name(self) -> str:
        """Return the Organization name."""
        return self._name

    @property
    def description(self) -> str:
        """Return the Organization description."""
        return self._description

    @property
    def ceo_agent_id(self) -> str | None:
        """Return the optional CEO Agent identifier."""
        return self._ceo_agent_id

    def _set_ceo_agent_id(self, agent_id: str | None) -> None:
        """Update the CEO reference after external validation."""
        if agent_id is not None:
            agent_id = self._validate_uuid(agent_id, "CEO Agent ID")

        self._ceo_agent_id = agent_id
