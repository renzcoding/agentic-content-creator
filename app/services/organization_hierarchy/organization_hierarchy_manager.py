"""Coordinate leadership assignments across the organizational hierarchy."""

from app.core.agent_registry import AgentRegistry
from app.departments.department_registry import DepartmentRegistry
from app.divisions.division_registry import DivisionRegistry
from app.organizations.organization_registry import OrganizationRegistry


class OrganizationHierarchyManager:
    """Manage Organization CEO and Department Head assignments."""

    def __init__(
        self,
        organization_registry: OrganizationRegistry,
        department_registry: DepartmentRegistry,
        division_registry: DivisionRegistry,
        agent_registry: AgentRegistry,
    ) -> None:
        """Initialize hierarchy management with shared registries."""
        dependencies = (
            (organization_registry, OrganizationRegistry, "Organization"),
            (department_registry, DepartmentRegistry, "Department"),
            (division_registry, DivisionRegistry, "Division"),
            (agent_registry, AgentRegistry, "Agent"),
        )

        for dependency, expected_type, label in dependencies:
            if not isinstance(dependency, expected_type):
                raise TypeError(
                    f"{label} registry must be a "
                    f"{expected_type.__name__} instance."
                )

        if department_registry.division_registry is not division_registry:
            raise ValueError(
                "DepartmentRegistry must use the supplied DivisionRegistry."
            )

        self.organization_registry = organization_registry
        self.department_registry = department_registry
        self.division_registry = division_registry
        self.agent_registry = agent_registry

    def set_ceo(
        self,
        organization_id: str,
        agent_id: str | None,
    ) -> None:
        """Assign or clear an Organization CEO."""
        organization = self.organization_registry.get(organization_id)
        if organization is None:
            raise ValueError(
                f"Organization '{organization_id}' is not registered."
            )

        if agent_id is not None:
            agent = self.agent_registry.get(agent_id)
            if agent is None:
                raise ValueError(
                    f"CEO Agent '{agent_id}' is not registered."
                )
            agent_id = agent.agent_id

        organization._set_ceo_agent_id(agent_id)

    def set_department_head(
        self,
        department_id: str,
        agent_id: str | None,
    ) -> None:
        """Assign or clear a Department Head."""
        department = self.department_registry.get(department_id)
        if department is None:
            raise ValueError(
                f"Department '{department_id}' is not registered."
            )

        if agent_id is None:
            department._set_department_head_agent_id(None)
            return

        agent = self.agent_registry.get(agent_id)
        if agent is None:
            raise ValueError(
                f"Department Head Agent '{agent_id}' is not registered."
            )

        department_division_ids = set(
            self.department_registry.list_divisions(department_id)
        )

        memberships = [
            self.division_registry.get(division_id)
            for division_id in department_division_ids
        ]

        if not any(
            division is not None
            and division.has_agent(agent.agent_id)
            for division in memberships
        ):
            raise ValueError(
                "Department Head must belong to a Division "
                "assigned to the Department."
            )

        department._set_department_head_agent_id(agent.agent_id)

    def validate_hierarchy(self) -> None:
        """Validate leadership references across registered entities."""
        registered_agent_ids = {
            agent.agent_id
            for agent in self.agent_registry.list_agents()
        }

        for organization in self.organization_registry.list_organizations():
            ceo_agent_id = organization.ceo_agent_id
            if (
                ceo_agent_id is not None
                and ceo_agent_id not in registered_agent_ids
            ):
                raise ValueError(
                    f"Organization '{organization.organization_id}' "
                    f"references unknown CEO Agent '{ceo_agent_id}'."
                )

        for department in self.department_registry.list_departments():
            if (
                self.organization_registry.get(department.organization_id)
                is None
            ):
                raise ValueError(
                    f"Department '{department.department_id}' references "
                    "an unregistered Organization."
                )

            head_agent_id = department.department_head_agent_id
            if head_agent_id is None:
                continue

            if head_agent_id not in registered_agent_ids:
                raise ValueError(
                    f"Department '{department.department_id}' references "
                    f"unknown Department Head Agent '{head_agent_id}'."
                )

            division_ids = self.department_registry.list_divisions(
                department.department_id
            )

            if not any(
                (
                    division := self.division_registry.get(division_id)
                ) is not None
                and division.has_agent(head_agent_id)
                for division_id in division_ids
            ):
                raise ValueError(
                    f"Department '{department.department_id}' has a "
                    "Department Head outside its assigned Divisions."
                )

    def validate_agent_division_change(
        self,
        agent_id: str,
        target_division_id: str | None,
    ) -> None:
        """Ensure Department Heads remain in an assigned Department Division."""
        for department in self.department_registry.list_departments():
            if department.department_head_agent_id != agent_id:
                continue

            assigned_division_ids = self.department_registry.list_divisions(
                department.department_id
            )

            if target_division_id not in assigned_division_ids:
                raise ValueError(
                    "Department Head must remain in a Division "
                    "assigned to its Department."
                )

    def validate_agent_unregistration(self, agent_id: str) -> None:
        """Prevent unregistering Agents with active leadership assignments."""
        for organization in self.organization_registry.list_organizations():
            if organization.ceo_agent_id == agent_id:
                raise ValueError(
                    "Cannot unregister an Agent assigned as an Organization CEO."
                )

        for department in self.department_registry.list_departments():
            if department.department_head_agent_id == agent_id:
                raise ValueError(
                    "Cannot unregister an Agent assigned as a Department Head."
                )
