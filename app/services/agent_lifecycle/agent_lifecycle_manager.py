from app.agents.base_agent import BaseAgent
from app.core.agent_registry import AgentRegistry
from app.divisions.division_registry import DivisionRegistry
from app.tasks.agent_capability_assignment_registry import (
    AgentCapabilityAssignmentRegistry,
)
from app.services.agent_configuration.agent_configuration_manager import (
    AgentConfigurationManager,
)
from app.services.organization_hierarchy.organization_hierarchy_manager import (
    OrganizationHierarchyManager,
)


class AgentLifecycleManager:
    """Coordinate Agent lifecycle and organizational relationships."""

    def __init__(
        self,
        agent_registry: AgentRegistry | None = None,
        division_registry: DivisionRegistry | None = None,
        configuration_manager: AgentConfigurationManager | None = None,
        organization_hierarchy_manager: OrganizationHierarchyManager | None = None,
        capability_assignment_registry: AgentCapabilityAssignmentRegistry | None = None,
    ) -> None:
        """Initialize lifecycle coordination with shared registries."""
        if agent_registry is not None and not isinstance(
            agent_registry,
            AgentRegistry,
        ):
            raise TypeError("Agent registry must be an AgentRegistry instance.")

        if division_registry is not None and not isinstance(
            division_registry,
            DivisionRegistry,
        ):
            raise TypeError(
                "Division registry must be a DivisionRegistry instance."
            )

        if configuration_manager is not None and not isinstance(
            configuration_manager,
            AgentConfigurationManager,
        ):
            raise TypeError(
                "Configuration manager must be an "
                "AgentConfigurationManager instance."
            )

        if capability_assignment_registry is not None and not isinstance(
            capability_assignment_registry,
            AgentCapabilityAssignmentRegistry,
        ):
            raise TypeError(
                "Capability assignment registry must be an "
                "AgentCapabilityAssignmentRegistry instance."
            )

        if organization_hierarchy_manager is not None and not isinstance(
            organization_hierarchy_manager,
            OrganizationHierarchyManager,
        ):
            raise TypeError(
                "Organization hierarchy manager must be an "
                "OrganizationHierarchyManager instance."
            )

        if (
            configuration_manager is not None
            and agent_registry is not None
            and configuration_manager.agent_registry is not agent_registry
        ):
            raise ValueError(
                "Lifecycle and configuration managers must share "
                "the same Agent registry."
            )

        self.agent_registry = (
            configuration_manager.agent_registry
            if configuration_manager is not None
            else (
                agent_registry
                if agent_registry is not None
                else AgentRegistry()
            )
        )
        self.division_registry = (
            division_registry
            if division_registry is not None
            else DivisionRegistry()
        )
        self.configuration_manager = configuration_manager
        self.capability_assignment_registry = capability_assignment_registry

        if (
            capability_assignment_registry is not None
            and capability_assignment_registry.agent_registry
            is not self.agent_registry
        ):
            raise ValueError(
                "Lifecycle and capability assignment registries must "
                "share the same Agent registry."
            )

        if (
            organization_hierarchy_manager is not None
            and organization_hierarchy_manager.agent_registry
            is not self.agent_registry
        ):
            raise ValueError(
                "Lifecycle and hierarchy managers must share "
                "the same Agent registry."
            )

        if (
            organization_hierarchy_manager is not None
            and organization_hierarchy_manager.division_registry
            is not self.division_registry
        ):
            raise ValueError(
                "Lifecycle and hierarchy managers must share "
                "the same Division registry."
            )

        self.organization_hierarchy_manager = organization_hierarchy_manager

    def assign_agent_to_division(
        self,
        agent_id: str,
        division_id: str,
    ) -> None:
        """Assign a registered Agent to one Division."""
        agent = self.agent_registry.get(agent_id)
        if agent is None:
            raise ValueError(f"Agent '{agent_id}' is not registered.")

        division = self.division_registry.get(division_id)
        if division is None:
            raise ValueError(f"Division '{division_id}' is not registered.")

        if agent.division_id is not None:
            raise ValueError("Agent already belongs to a Division.")

        existing_memberships = [
            item
            for item in self.division_registry.list_divisions()
            if item.has_agent(agent.agent_id)
        ]
        if existing_memberships:
            raise ValueError("Agent already has an existing Division membership.")

        division.assign_agent(agent.agent_id)

        try:
            agent._update_organization(
                division.division_id,
                agent.manager_agent_id,
            )
        except Exception:
            division.remove_agent(agent.agent_id)
            raise

    def remove_agent_from_division(
        self,
        agent_id: str,
        division_id: str,
    ) -> None:
        """Remove a registered Agent from its current Division."""
        agent = self.agent_registry.get(agent_id)
        if agent is None:
            raise ValueError(f"Agent '{agent_id}' is not registered.")

        division = self.division_registry.get(division_id)
        if division is None:
            raise ValueError(f"Division '{division_id}' is not registered.")

        if not division.has_agent(agent.agent_id):
            raise ValueError("Agent is not a member of this Division.")

        if agent.division_id != division.division_id:
            raise ValueError(
                "Agent Division metadata does not match Division membership."
            )

        if self.organization_hierarchy_manager is not None:
            self.organization_hierarchy_manager.validate_agent_division_change(
                agent.agent_id,
                None,
            )

        division.remove_agent(agent.agent_id)

        try:
            agent._update_organization(
                None,
                agent.manager_agent_id,
            )
        except Exception:
            division.assign_agent(agent.agent_id)
            raise

    def reassign_agent(
        self,
        agent_id: str,
        target_division_id: str,
    ) -> None:
        """Move an Agent between Divisions while preserving consistency."""
        agent = self.agent_registry.get(agent_id)
        if agent is None:
            raise ValueError(f"Agent '{agent_id}' is not registered.")

        if agent.division_id is None:
            raise ValueError("Agent does not belong to a source Division.")

        source_division = self.division_registry.get(agent.division_id)
        if source_division is None:
            raise ValueError("Agent source Division is not registered.")

        target_division = self.division_registry.get(target_division_id)
        if target_division is None:
            raise ValueError(
                f"Target Division '{target_division_id}' is not registered."
            )

        if source_division.division_id == target_division.division_id:
            raise ValueError("Agent already belongs to the target Division.")

        if not source_division.has_agent(agent.agent_id):
            raise ValueError(
                "Agent source Division membership is inconsistent."
            )

        if agent.agent_id == source_division.division_head_agent_id:
            raise ValueError(
                "Release the Division Head designation before reassignment."
            )

        existing_memberships = [
            division
            for division in self.division_registry.list_divisions()
            if division.has_agent(agent.agent_id)
        ]
        if len(existing_memberships) != 1:
            raise ValueError(
                "Agent must have exactly one source Division membership."
            )

        if target_division.has_agent(agent.agent_id):
            raise ValueError("Agent already belongs to the target Division.")

        if self.organization_hierarchy_manager is not None:
            self.organization_hierarchy_manager.validate_agent_division_change(
                agent.agent_id,
                target_division.division_id,
            )

        source_division.remove_agent(agent.agent_id)

        try:
            target_division.assign_agent(agent.agent_id)
            agent._update_organization(
                target_division.division_id,
                agent.manager_agent_id,
            )
        except Exception:
            if target_division.has_agent(agent.agent_id):
                target_division.remove_agent(agent.agent_id)

            source_division.assign_agent(agent.agent_id)
            raise

    def set_agent_manager(
        self,
        agent_id: str,
        manager_agent_id: str | None,
    ) -> None:
        """Set or clear an Agent's direct reporting manager."""
        agent = self.agent_registry.get(agent_id)
        if agent is None:
            raise ValueError(f"Agent '{agent_id}' is not registered.")

        if manager_agent_id is None:
            agent._update_organization(agent.division_id, None)
            return

        manager = self.agent_registry.get(manager_agent_id)
        if manager is None:
            raise ValueError(
                f"Manager Agent '{manager_agent_id}' is not registered."
            )

        if agent.agent_id == manager.agent_id:
            raise ValueError("An Agent cannot manage itself.")

        visited: set[str] = set()
        current_manager_id: str | None = manager.agent_id

        while current_manager_id is not None:
            if current_manager_id == agent.agent_id:
                raise ValueError("Circular reporting relationships are not allowed.")

            if current_manager_id in visited:
                raise ValueError(
                    "Existing circular reporting relationship detected."
                )

            visited.add(current_manager_id)
            current_manager = self.agent_registry.get(current_manager_id)

            if current_manager is None:
                raise ValueError(
                    f"Manager Agent '{current_manager_id}' is not registered."
                )

            current_manager_id = current_manager.manager_agent_id

        agent._update_organization(
            agent.division_id,
            manager.agent_id,
        )

    def set_division_head(
        self,
        division_id: str,
        agent_id: str | None,
    ) -> None:
        """Set or clear a Division Head designation."""
        division = self.division_registry.get(division_id)
        if division is None:
            raise ValueError(f"Division '{division_id}' is not registered.")

        if agent_id is None:
            division.set_division_head(None)
            return

        agent = self.agent_registry.get(agent_id)
        if agent is None:
            raise ValueError(f"Agent '{agent_id}' is not registered.")

        if not division.has_agent(agent.agent_id):
            raise ValueError("Division Head must be a Division member.")

        if agent.division_id != division.division_id:
            raise ValueError(
                "Agent Division metadata does not match Division membership."
            )

        division.set_division_head(agent.agent_id)

    def unregister_agent(self, agent_id: str) -> BaseAgent:
        """Unregister an Agent and clean up its organizational references."""
        agent = self.agent_registry.get(agent_id)
        if agent is None:
            raise ValueError(f"Agent '{agent_id}' is not registered.")

        if self.organization_hierarchy_manager is not None:
            self.organization_hierarchy_manager.validate_agent_unregistration(
                agent.agent_id
            )

        direct_reports = [
            item
            for item in self.agent_registry.list_agents()
            if item.manager_agent_id == agent.agent_id
        ]
        if direct_reports:
            raise ValueError(
                "Cannot unregister an Agent with direct reports."
            )

        memberships = [
            division
            for division in self.division_registry.list_divisions()
            if division.has_agent(agent.agent_id)
        ]

        source_division = None

        if agent.division_id is None:
            if memberships:
                raise ValueError(
                    "Agent has Division membership without matching metadata."
                )
        else:
            source_division = self.division_registry.get(agent.division_id)

            if (
                source_division is None
                or len(memberships) != 1
                or memberships[0] is not source_division
            ):
                raise ValueError(
                    "Agent Division metadata and membership are inconsistent."
                )

        original_division_id = agent.division_id
        original_manager_id = agent.manager_agent_id
        original_head_id = (
            source_division.division_head_agent_id
            if source_division is not None
            else None
        )

        configuration = None
        configuration_was_registered = False
        capability_ids = (
            self.capability_assignment_registry.get_capability_ids(
                agent.agent_id
            )
            if self.capability_assignment_registry is not None
            else []
        )

        if self.configuration_manager is not None:
            configuration_registry = (
                self.configuration_manager.configuration_registry
            )
            configurations = configuration_registry.list_configurations()
            configuration_was_registered = agent.agent_id in configurations
            configuration = configurations.get(agent.agent_id)

        try:
            if source_division is not None:
                if original_head_id == agent.agent_id:
                    source_division.set_division_head(None)

                source_division.remove_agent(agent.agent_id)

            agent._update_organization(None, None)

            if self.configuration_manager is not None:
                removed_agent = self.configuration_manager.unregister_agent(
                    agent.agent_id
                )
            else:
                removed_agent = self.agent_registry.unregister(agent.agent_id)

            if removed_agent is not agent:
                raise RuntimeError(
                    "Agent registry did not return the expected Agent."
                )

            if self.capability_assignment_registry is not None:
                self.capability_assignment_registry.unassign_all_for_agent(
                    agent.agent_id
                )

        except Exception as error:
            try:
                if self.agent_registry.get(agent.agent_id) is None:
                    self.agent_registry.register(agent)

                if (
                    self.configuration_manager is not None
                    and configuration_was_registered
                ):
                    configuration_registry = (
                        self.configuration_manager.configuration_registry
                    )
                    configurations = (
                        configuration_registry.list_configurations()
                    )

                    if agent.agent_id not in configurations:
                        configuration_registry.register(
                            agent.agent_id,
                            configuration,
                        )

                if self.capability_assignment_registry is not None:
                    current_capability_ids = (
                        self.capability_assignment_registry.get_capability_ids(
                            agent.agent_id
                        )
                    )

                    if current_capability_ids != capability_ids:
                        for capability_id in current_capability_ids:
                            self.capability_assignment_registry.unassign(
                                agent.agent_id,
                                capability_id,
                            )

                        for capability_id in capability_ids:
                            self.capability_assignment_registry.assign(
                                agent.agent_id,
                                capability_id,
                            )

                if source_division is not None:
                    if not source_division.has_agent(agent.agent_id):
                        source_division.assign_agent(agent.agent_id)

                    source_division.set_division_head(original_head_id)

                agent._update_organization(
                    original_division_id,
                    original_manager_id,
                )

            except Exception as rollback_error:
                raise RuntimeError(
                    "Agent unregistration failed and rollback was incomplete."
                ) from rollback_error

            raise error

        return agent

    def validate_organization(self) -> None:
        """Validate organizational references across all registered entities."""
        agents = self.agent_registry.list_agents()
        agents_by_id = {
            agent.agent_id: agent
            for agent in agents
        }
        agent_ids = set(agents_by_id)

        # Validate that every Division member and Division Head exists.
        self.division_registry.validate_agent_references(agent_ids)

        memberships: dict[str, list[str]] = {}

        for division in self.division_registry.list_divisions():
            for member_id in division.agent_ids:
                memberships.setdefault(member_id, []).append(
                    division.division_id
                )

        # Validate Division membership in both directions.
        for agent in agents:
            agent_memberships = memberships.get(agent.agent_id, [])

            if len(agent_memberships) > 1:
                raise ValueError(
                    f"Agent '{agent.agent_id}' belongs to multiple Divisions."
                )

            if agent.division_id is None:
                if agent_memberships:
                    raise ValueError(
                        f"Agent '{agent.agent_id}' has Division membership "
                        "without matching metadata."
                    )
                continue

            if not agent_memberships:
                raise ValueError(
                    f"Agent '{agent.agent_id}' references Division "
                    f"'{agent.division_id}' without membership."
                )

            if agent_memberships[0] != agent.division_id:
                raise ValueError(
                    f"Agent '{agent.agent_id}' Division metadata does not "
                    "match its membership."
                )

        # Validate direct manager references.
        for agent in agents:
            manager_id = agent.manager_agent_id

            if manager_id is None:
                continue

            if not isinstance(manager_id, str):
                raise ValueError(
                    f"Agent '{agent.agent_id}' has an invalid manager reference."
                )

            if manager_id == agent.agent_id:
                raise ValueError(
                    f"Agent '{agent.agent_id}' cannot manage itself."
                )

            if manager_id not in agents_by_id:
                raise ValueError(
                    f"Agent '{agent.agent_id}' references unknown Manager "
                    f"Agent '{manager_id}'."
                )

        # Detect cycles throughout every reporting chain.
        for agent in agents:
            visited: set[str] = set()
            current_id: str | None = agent.agent_id

            while current_id is not None:
                if current_id in visited:
                    raise ValueError(
                        "Circular reporting relationships are not allowed."
                    )

                visited.add(current_id)
                current_agent = agents_by_id.get(current_id)

                if current_agent is None:
                    break

                current_id = current_agent.manager_agent_id

        if self.organization_hierarchy_manager is not None:
            self.organization_hierarchy_manager.validate_hierarchy()

    def register_agent(self, agent: BaseAgent) -> None:
        """Register an Agent and synchronize its initial organization."""
        if not isinstance(agent, BaseAgent):
            raise TypeError("Agent must be a BaseAgent instance.")

        agent_id = agent.agent_id

        if self.agent_registry.get(agent_id) is not None:
            raise ValueError(f"Agent '{agent_id}' is already registered.")

        if agent.manager_agent_id is not None:
            if self.agent_registry.get(agent.manager_agent_id) is None:
                raise ValueError(
                    "The Agent's direct manager must be registered first."
                )

        target_division = None

        if agent.division_id is not None:
            target_division = self.division_registry.get(agent.division_id)

            if target_division is None:
                raise ValueError(
                    f"Division '{agent.division_id}' is not registered."
                )

        existing_memberships = [
            division
            for division in self.division_registry.list_divisions()
            if division.has_agent(agent_id)
        ]

        if existing_memberships:
            raise ValueError(
                "Agent already has an existing Division membership."
            )

        if self.configuration_manager is not None:
            self.configuration_manager.register_agent(agent)
        else:
            self.agent_registry.register(agent)

        try:
            if target_division is not None:
                target_division.assign_agent(agent_id)
        except Exception:
            if self.configuration_manager is not None:
                self.configuration_manager.unregister_agent(agent_id)
            else:
                self.agent_registry.unregister(agent_id)
            raise
