"""Provide the base Department entity."""

from uuid import UUID, uuid4


class BaseDepartment:
    """Represent a Department belonging to an Organization."""

    def __init__(
        self,
        organization_id: str,
        name: str,
        description: str = "",
        department_id: str | None = None,
        department_head_agent_id: str | None = None,
    ) -> None:
        """Initialize a Department with permanent identifiers."""
        organization_id = self._validate_uuid(organization_id, "Organization ID")

        if not isinstance(name, str) or not name.strip():
            raise ValueError("Department name must be a non-empty string.")

        if not isinstance(description, str):
            raise TypeError("Department description must be a string.")

        if department_id is None:
            department_id = str(uuid4())

        department_id = self._validate_uuid(department_id, "Department ID")

        if department_head_agent_id is not None:
            department_head_agent_id = self._validate_uuid(
                department_head_agent_id,
                "Department Head Agent ID",
            )

        self._department_id = department_id
        self._organization_id = organization_id
        self._name = name.strip()
        self._description = description.strip()
        self._department_head_agent_id = department_head_agent_id

    @staticmethod
    def _validate_uuid(value: str, label: str) -> str:
        """Validate and normalize a UUID v4 identifier."""
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{label} must be a non-empty UUID string.")

        try:
            parsed_uuid = UUID(value)
        except (ValueError, AttributeError, TypeError) as exc:
            raise ValueError(f"{label} must be a valid UUID v4.") from exc

        if parsed_uuid.version != 4:
            raise ValueError(f"{label} must be a valid UUID v4.")

        return str(parsed_uuid)

    @property
    def department_id(self) -> str:
        """Return the permanent Department identifier."""
        return self._department_id

    @property
    def organization_id(self) -> str:
        """Return the owning Organization identifier."""
        return self._organization_id

    @property
    def name(self) -> str:
        """Return the Department name."""
        return self._name

    @property
    def description(self) -> str:
        """Return the Department description."""
        return self._description

    @property
    def department_head_agent_id(self) -> str | None:
        """Return the optional Department Head Agent identifier."""
        return self._department_head_agent_id

    def _set_department_head_agent_id(self, agent_id: str | None) -> None:
        """Update the Department Head reference after external validation."""
        if agent_id is not None:
            agent_id = self._validate_uuid(
                agent_id,
                "Department Head Agent ID",
            )

        self._department_head_agent_id = agent_id
