"""Provide centralized Organization registration."""

from app.organizations.base_organization import BaseOrganization


class OrganizationRegistry:
    """Register and retrieve Organization entities."""

    def __init__(self) -> None:
        """Initialize the Organization registry."""
        self._organizations: dict[str, BaseOrganization] = {}
        self._department_registries: list[object] = []

    def register_department_registry(self, registry: object) -> None:
        """Register a dependent Department registry."""
        if not callable(getattr(registry, "list_departments", None)):
            raise TypeError(
                "Department registry must provide list_departments()."
            )

        if registry not in self._department_registries:
            self._department_registries.append(registry)

    def register(self, organization: BaseOrganization) -> None:
        """Register an Organization by its permanent identifier."""
        if not isinstance(organization, BaseOrganization):
            raise TypeError(
                "Organization must be a BaseOrganization instance."
            )

        organization_id = organization.organization_id

        if organization_id in self._organizations:
            raise ValueError(
                f"Organization '{organization_id}' is already registered."
            )

        self._organizations[organization_id] = organization

    def get(self, organization_id: str) -> BaseOrganization | None:
        """Return an Organization by identifier."""
        self._validate_organization_id(organization_id)
        return self._organizations.get(organization_id)

    def list_organizations(self) -> list[BaseOrganization]:
        """Return all registered Organizations."""
        return list(self._organizations.values())

    def unregister(
        self,
        organization_id: str,
    ) -> BaseOrganization | None:
        """Remove and return an Organization by identifier."""
        self._validate_organization_id(organization_id)

        for registry in self._department_registries:
            if registry.list_departments(organization_id):
                raise ValueError(
                    "Organization still has registered Departments."
                )

        return self._organizations.pop(organization_id, None)

    @staticmethod
    def _validate_organization_id(organization_id: str) -> None:
        """Validate an Organization identifier."""
        if not isinstance(organization_id, str):
            raise TypeError("Organization ID must be a string.")

        if not organization_id.strip():
            raise ValueError("Organization ID must not be empty.")
