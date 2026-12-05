import unittest
from unittest.mock import Mock

from app.agents.base_agent import BaseAgent
from app.core.agent_registry import AgentRegistry
from app.departments.base_department import BaseDepartment
from app.departments.department_registry import DepartmentRegistry
from app.organizations.base_organization import BaseOrganization
from app.organizations.organization_registry import OrganizationRegistry
from app.services.organization_hierarchy import OrganizationHierarchyManager
from app.divisions.base_division import BaseDivision
from app.divisions.division_registry import DivisionRegistry
from app.services.agent_configuration import AgentConfigurationManager
from app.services.agent_lifecycle import AgentLifecycleManager
from app.services.llm.agent_model_configuration import AgentModelConfiguration
from app.tasks.agent_capability import AgentCapability
from app.tasks.agent_capability_assignment_registry import (
    AgentCapabilityAssignmentRegistry,
)
from app.tasks.agent_capability_registry import AgentCapabilityRegistry


class StubAgent(BaseAgent):
    """Provide a lightweight Agent for lifecycle tests."""

    def run(self, task: str) -> str:
        """Return the supplied task."""
        return task


class TestAgentLifecycleManager(unittest.TestCase):
    """Test Agent lifecycle coordination and initial registration."""

    def setUp(self):
        """Create isolated registries and organizational components."""
        self.agent_registry = AgentRegistry()
        self.division_registry = DivisionRegistry()
        self.division = BaseDivision(
            division_id="engineering_technology",
            name="Engineering & Technology",
        )
        self.division_registry.register(self.division)

        self.manager = AgentLifecycleManager(
            agent_registry=self.agent_registry,
            division_registry=self.division_registry,
        )

    def test_initializes_default_registries(self):
        manager = AgentLifecycleManager()

        self.assertIsInstance(manager.agent_registry, AgentRegistry)
        self.assertIsInstance(manager.division_registry, DivisionRegistry)
        self.assertIsNone(manager.configuration_manager)

    def test_uses_configuration_manager_agent_registry(self):
        configuration_manager = AgentConfigurationManager()

        manager = AgentLifecycleManager(
            configuration_manager=configuration_manager,
        )

        self.assertIs(
            manager.agent_registry,
            configuration_manager.agent_registry,
        )

    def test_rejects_different_agent_registry_from_configuration_manager(self):
        configuration_manager = AgentConfigurationManager()

        with self.assertRaises(ValueError):
            AgentLifecycleManager(
                agent_registry=AgentRegistry(),
                configuration_manager=configuration_manager,
            )

    def test_rejects_invalid_capability_assignment_registry(self):
        with self.assertRaises(TypeError):
            AgentLifecycleManager(
                agent_registry=self.agent_registry,
                capability_assignment_registry=object(),
            )

    def test_rejects_capability_assignment_registry_with_different_agent_registry(self):
        capability_registry = AgentCapabilityRegistry()
        assignment_registry = AgentCapabilityAssignmentRegistry(
            AgentRegistry(),
            capability_registry,
        )

        with self.assertRaisesRegex(ValueError, "same Agent registry"):
            AgentLifecycleManager(
                agent_registry=self.agent_registry,
                capability_assignment_registry=assignment_registry,
            )

    def test_unregisters_agent_and_cleans_up_capability_assignments(self):
        capability_registry = AgentCapabilityRegistry()
        first_capability = AgentCapability("Content Writing")
        second_capability = AgentCapability("Content Research")

        capability_registry.register(first_capability)
        capability_registry.register(second_capability)

        assignment_registry = AgentCapabilityAssignmentRegistry(
            self.agent_registry,
            capability_registry,
        )
        manager = AgentLifecycleManager(
            agent_registry=self.agent_registry,
            division_registry=self.division_registry,
            capability_assignment_registry=assignment_registry,
        )

        agent = StubAgent("Writer", "Content creation")
        manager.register_agent(agent)

        assignment_registry.assign(
            agent.agent_id,
            first_capability.capability_id,
        )
        assignment_registry.assign(
            agent.agent_id,
            second_capability.capability_id,
        )

        manager.unregister_agent(agent.agent_id)

        self.assertIsNone(self.agent_registry.get(agent.agent_id))
        self.assertEqual(
            assignment_registry.get_capability_ids(agent.agent_id),
            [],
        )
        self.assertEqual(
            assignment_registry.get_agent_ids(first_capability.capability_id),
            [],
        )
        self.assertEqual(
            assignment_registry.get_agent_ids(second_capability.capability_id),
            [],
        )

    def test_restores_capability_assignments_when_cleanup_fails_partially(self):
        capability_registry = AgentCapabilityRegistry()
        capabilities = [
            AgentCapability("Content Writing"),
            AgentCapability("Content Research"),
            AgentCapability("Content Editing"),
        ]

        for capability in capabilities:
            capability_registry.register(capability)

        assignment_registry = AgentCapabilityAssignmentRegistry(
            self.agent_registry,
            capability_registry,
        )
        manager = AgentLifecycleManager(
            agent_registry=self.agent_registry,
            division_registry=self.division_registry,
            capability_assignment_registry=assignment_registry,
        )

        agent = StubAgent(
            "Writer",
            "Content creation",
            division_id=self.division.division_id,
        )
        manager.register_agent(agent)

        original_capability_ids = [
            capability.capability_id for capability in capabilities
        ]

        for capability_id in original_capability_ids:
            assignment_registry.assign(agent.agent_id, capability_id)

        def partially_remove_then_fail(agent_id):
            assignment_registry.unassign(
                agent_id,
                original_capability_ids[0],
            )
            raise RuntimeError("Capability cleanup failed.")

        assignment_registry.unassign_all_for_agent = Mock(
            side_effect=partially_remove_then_fail
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Capability cleanup failed",
        ):
            manager.unregister_agent(agent.agent_id)

        self.assertIs(
            self.agent_registry.get(agent.agent_id),
            agent,
        )
        self.assertTrue(self.division.has_agent(agent.agent_id))
        self.assertEqual(
            agent.division_id,
            self.division.division_id,
        )
        self.assertEqual(
            assignment_registry.get_capability_ids(agent.agent_id),
            original_capability_ids,
        )

        for capability_id in original_capability_ids:
            self.assertIn(
                agent.agent_id,
                assignment_registry.get_agent_ids(capability_id),
            )

    def test_rejects_invalid_agent_registry(self):
        with self.assertRaises(TypeError):
            AgentLifecycleManager(agent_registry=object())

    def test_rejects_invalid_division_registry(self):
        with self.assertRaises(TypeError):
            AgentLifecycleManager(division_registry=object())

    def test_rejects_invalid_configuration_manager(self):
        with self.assertRaises(TypeError):
            AgentLifecycleManager(configuration_manager=object())

    def test_registers_agent_without_organizational_metadata(self):
        agent = StubAgent("Test Agent", "Testing")

        self.manager.register_agent(agent)

        self.assertIs(
            self.agent_registry.get(agent.agent_id),
            agent,
        )

    def test_registers_agent_and_assigns_initial_division(self):
        agent = StubAgent(
            "Test Agent",
            "Testing",
            division_id=self.division.division_id,
        )

        self.manager.register_agent(agent)

        self.assertIs(
            self.agent_registry.get(agent.agent_id),
            agent,
        )
        self.assertTrue(self.division.has_agent(agent.agent_id))

    def test_registers_agent_with_initial_model_configuration(self):
        configuration_manager = AgentConfigurationManager(
            agent_registry=self.agent_registry,
        )
        manager = AgentLifecycleManager(
            division_registry=self.division_registry,
            configuration_manager=configuration_manager,
        )
        agent = StubAgent("Test Agent", "Testing")
        configuration = AgentModelConfiguration(
            preferred_model_id="ollama_qwen",
            selection_strategy="preferred",
        )
        agent._update_model_configuration(configuration)

        manager.register_agent(agent)

        self.assertIs(
            configuration_manager.get_configuration(agent.agent_id),
            configuration,
        )

    def test_rejects_non_agent_registration(self):
        with self.assertRaises(TypeError):
            self.manager.register_agent(object())

    def test_rejects_duplicate_agent_registration(self):
        agent = StubAgent("Test Agent", "Testing")
        self.manager.register_agent(agent)

        with self.assertRaises(ValueError):
            self.manager.register_agent(agent)

    def test_rejects_agent_with_unregistered_manager(self):
        agent = StubAgent(
            "Test Agent",
            "Testing",
            manager_agent_id=StubAgent(
                "Unknown Manager",
                "Management",
            ).agent_id,
        )

        with self.assertRaises(ValueError):
            self.manager.register_agent(agent)

        self.assertIsNone(self.agent_registry.get(agent.agent_id))

    def test_rejects_agent_with_unknown_division(self):
        agent = StubAgent(
            "Test Agent",
            "Testing",
            division_id="unknown_division",
        )

        with self.assertRaises(ValueError):
            self.manager.register_agent(agent)

        self.assertIsNone(self.agent_registry.get(agent.agent_id))

    def test_rejects_agent_with_existing_division_membership(self):
        agent = StubAgent("Test Agent", "Testing")
        self.division.assign_agent(agent.agent_id)

        with self.assertRaises(ValueError):
            self.manager.register_agent(agent)

        self.assertIsNone(self.agent_registry.get(agent.agent_id))

    def test_rolls_back_registration_when_division_assignment_fails(self):
        configuration_manager = AgentConfigurationManager(
            agent_registry=self.agent_registry,
        )
        manager = AgentLifecycleManager(
            division_registry=self.division_registry,
            configuration_manager=configuration_manager,
        )
        agent = StubAgent(
            "Test Agent",
            "Testing",
            division_id=self.division.division_id,
        )
        self.division.assign_agent = Mock(
            side_effect=RuntimeError("Division assignment failed.")
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Division assignment failed",
        ):
            manager.register_agent(agent)

        self.assertIsNone(self.agent_registry.get(agent.agent_id))
        self.assertNotIn(
            agent.agent_id,
            configuration_manager.configuration_registry.list_configurations(),
        )
        self.assertFalse(self.division.has_agent(agent.agent_id))

    def test_assigns_registered_agent_to_division(self):
        agent = StubAgent("Test Agent", "Testing")
        self.manager.register_agent(agent)

        self.manager.assign_agent_to_division(
            agent.agent_id,
            self.division.division_id,
        )

        self.assertTrue(self.division.has_agent(agent.agent_id))
        self.assertEqual(agent.division_id, self.division.division_id)

    def test_rejects_assignment_for_unregistered_agent(self):
        agent = StubAgent("Unknown Agent", "Testing")

        with self.assertRaisesRegex(ValueError, "not registered"):
            self.manager.assign_agent_to_division(
                agent.agent_id,
                self.division.division_id,
            )

        self.assertFalse(self.division.has_agent(agent.agent_id))

    def test_rejects_assignment_to_unknown_division(self):
        agent = StubAgent("Test Agent", "Testing")
        self.manager.register_agent(agent)

        with self.assertRaisesRegex(ValueError, "not registered"):
            self.manager.assign_agent_to_division(
                agent.agent_id,
                "unknown_division",
            )

        self.assertIsNone(agent.division_id)

    def test_rejects_assignment_to_second_division(self):
        agent = StubAgent("Test Agent", "Testing")
        self.manager.register_agent(agent)
        self.manager.assign_agent_to_division(
            agent.agent_id,
            self.division.division_id,
        )

        another_division = BaseDivision(
            division_id="content_development",
            name="Content Development",
        )
        self.division_registry.register(another_division)

        with self.assertRaisesRegex(ValueError, "already belongs"):
            self.manager.assign_agent_to_division(
                agent.agent_id,
                another_division.division_id,
            )

        self.assertTrue(self.division.has_agent(agent.agent_id))
        self.assertFalse(another_division.has_agent(agent.agent_id))

    def test_rolls_back_assignment_when_metadata_update_fails(self):
        agent = StubAgent("Test Agent", "Testing")
        self.manager.register_agent(agent)
        agent._update_organization = Mock(
            side_effect=RuntimeError("Metadata update failed.")
        )

        with self.assertRaisesRegex(RuntimeError, "Metadata update failed"):
            self.manager.assign_agent_to_division(
                agent.agent_id,
                self.division.division_id,
            )

        self.assertFalse(self.division.has_agent(agent.agent_id))

    def test_removes_agent_from_division(self):
        agent = StubAgent(
            "Test Agent",
            "Testing",
            division_id=self.division.division_id,
        )
        self.manager.register_agent(agent)

        self.manager.remove_agent_from_division(
            agent.agent_id,
            self.division.division_id,
        )

        self.assertFalse(self.division.has_agent(agent.agent_id))
        self.assertIsNone(agent.division_id)

    def test_rejects_removing_unregistered_agent(self):
        agent = StubAgent("Unknown Agent", "Testing")

        with self.assertRaisesRegex(ValueError, "not registered"):
            self.manager.remove_agent_from_division(
                agent.agent_id,
                self.division.division_id,
            )

    def test_rejects_removing_agent_from_nonmember_division(self):
        agent = StubAgent("Test Agent", "Testing")
        self.manager.register_agent(agent)

        with self.assertRaisesRegex(ValueError, "not a member"):
            self.manager.remove_agent_from_division(
                agent.agent_id,
                self.division.division_id,
            )

    def test_rejects_removing_division_head(self):
        agent = StubAgent(
            "Division Head",
            "Management",
            division_id=self.division.division_id,
        )
        self.manager.register_agent(agent)
        self.division.set_division_head(agent.agent_id)

        with self.assertRaisesRegex(ValueError, "Release the Division Head"):
            self.manager.remove_agent_from_division(
                agent.agent_id,
                self.division.division_id,
            )

        self.assertTrue(self.division.has_agent(agent.agent_id))
        self.assertEqual(
            self.division.division_head_agent_id,
            agent.agent_id,
        )
        self.assertEqual(agent.division_id, self.division.division_id)

    def test_rolls_back_removal_when_metadata_update_fails(self):
        agent = StubAgent(
            "Test Agent",
            "Testing",
            division_id=self.division.division_id,
        )
        self.manager.register_agent(agent)
        agent._update_organization = Mock(
            side_effect=RuntimeError("Metadata update failed.")
        )

        with self.assertRaisesRegex(RuntimeError, "Metadata update failed"):
            self.manager.remove_agent_from_division(
                agent.agent_id,
                self.division.division_id,
            )

        self.assertTrue(self.division.has_agent(agent.agent_id))

    def test_sets_agent_manager(self):
        manager_agent = StubAgent("Manager", "Management")
        agent = StubAgent("Specialist", "Execution")
        self.manager.register_agent(manager_agent)
        self.manager.register_agent(agent)

        self.manager.set_agent_manager(
            agent.agent_id,
            manager_agent.agent_id,
        )

        self.assertEqual(agent.manager_agent_id, manager_agent.agent_id)

    def test_clears_agent_manager(self):
        manager_agent = StubAgent("Manager", "Management")
        agent = StubAgent(
            "Specialist",
            "Execution",
            manager_agent_id=manager_agent.agent_id,
        )
        self.manager.register_agent(manager_agent)
        self.manager.register_agent(agent)

        self.manager.set_agent_manager(agent.agent_id, None)

        self.assertIsNone(agent.manager_agent_id)

    def test_rejects_unregistered_agent_manager_assignment(self):
        agent = StubAgent("Specialist", "Execution")
        unknown_manager = StubAgent("Unknown Manager", "Management")
        self.manager.register_agent(agent)

        with self.assertRaisesRegex(ValueError, "not registered"):
            self.manager.set_agent_manager(
                agent.agent_id,
                unknown_manager.agent_id,
            )

        self.assertIsNone(agent.manager_agent_id)

    def test_rejects_self_management(self):
        agent = StubAgent("Agent", "Execution")
        self.manager.register_agent(agent)

        with self.assertRaisesRegex(ValueError, "cannot manage itself"):
            self.manager.set_agent_manager(
                agent.agent_id,
                agent.agent_id,
            )

        self.assertIsNone(agent.manager_agent_id)

    def test_rejects_circular_reporting_relationship(self):
        first = StubAgent("First", "Management")
        second = StubAgent(
            "Second",
            "Management",
            manager_agent_id=first.agent_id,
        )
        third = StubAgent(
            "Third",
            "Management",
            manager_agent_id=second.agent_id,
        )

        self.manager.register_agent(first)
        self.manager.register_agent(second)
        self.manager.register_agent(third)

        with self.assertRaisesRegex(ValueError, "Circular reporting"):
            self.manager.set_agent_manager(
                first.agent_id,
                third.agent_id,
            )

        self.assertIsNone(first.manager_agent_id)

    def test_allows_manager_from_another_division(self):
        manager_agent = StubAgent("Director", "Management")
        agent = StubAgent(
            "Specialist",
            "Execution",
            division_id=self.division.division_id,
        )
        self.manager.register_agent(manager_agent)
        self.manager.register_agent(agent)

        self.manager.set_agent_manager(
            agent.agent_id,
            manager_agent.agent_id,
        )

        self.assertEqual(agent.manager_agent_id, manager_agent.agent_id)
        self.assertEqual(agent.division_id, self.division.division_id)

    def test_sets_division_head(self):
        agent = StubAgent(
            "Division Head",
            "Management",
            division_id=self.division.division_id,
        )
        self.manager.register_agent(agent)

        self.manager.set_division_head(
            self.division.division_id,
            agent.agent_id,
        )

        self.assertEqual(
            self.division.division_head_agent_id,
            agent.agent_id,
        )

    def test_clears_division_head(self):
        agent = StubAgent(
            "Division Head",
            "Management",
            division_id=self.division.division_id,
        )
        self.manager.register_agent(agent)
        self.manager.set_division_head(
            self.division.division_id,
            agent.agent_id,
        )

        self.manager.set_division_head(
            self.division.division_id,
            None,
        )

        self.assertIsNone(self.division.division_head_agent_id)

    def test_rejects_unregistered_division_head(self):
        agent = StubAgent("Unknown Head", "Management")

        with self.assertRaisesRegex(ValueError, "not registered"):
            self.manager.set_division_head(
                self.division.division_id,
                agent.agent_id,
            )

        self.assertIsNone(self.division.division_head_agent_id)

    def test_rejects_division_head_outside_membership(self):
        agent = StubAgent("External Agent", "Management")
        self.manager.register_agent(agent)

        with self.assertRaisesRegex(ValueError, "must be a Division member"):
            self.manager.set_division_head(
                self.division.division_id,
                agent.agent_id,
            )

        self.assertIsNone(self.division.division_head_agent_id)

    def test_reassigns_agent_between_divisions(self):
        agent = StubAgent(
            "Test Agent",
            "Testing",
            division_id=self.division.division_id,
        )
        self.manager.register_agent(agent)

        target = BaseDivision(
            division_id="content_development",
            name="Content Development",
        )
        self.division_registry.register(target)

        self.manager.reassign_agent(
            agent.agent_id,
            target.division_id,
        )

        self.assertFalse(self.division.has_agent(agent.agent_id))
        self.assertTrue(target.has_agent(agent.agent_id))
        self.assertEqual(agent.division_id, target.division_id)

    def test_rejects_reassignment_without_source_division(self):
        agent = StubAgent("Test Agent", "Testing")
        self.manager.register_agent(agent)

        target = BaseDivision(
            division_id="content_development",
            name="Content Development",
        )
        self.division_registry.register(target)

        with self.assertRaisesRegex(ValueError, "source Division"):
            self.manager.reassign_agent(
                agent.agent_id,
                target.division_id,
            )

    def test_rejects_reassignment_of_division_head(self):
        agent = StubAgent(
            "Division Head",
            "Management",
            division_id=self.division.division_id,
        )
        self.manager.register_agent(agent)
        self.manager.set_division_head(
            self.division.division_id,
            agent.agent_id,
        )

        target = BaseDivision(
            division_id="content_development",
            name="Content Development",
        )
        self.division_registry.register(target)

        with self.assertRaisesRegex(ValueError, "Release the Division Head"):
            self.manager.reassign_agent(
                agent.agent_id,
                target.division_id,
            )

        self.assertTrue(self.division.has_agent(agent.agent_id))
        self.assertFalse(target.has_agent(agent.agent_id))

    def test_rejects_reassignment_to_same_division(self):
        agent = StubAgent(
            "Test Agent",
            "Testing",
            division_id=self.division.division_id,
        )
        self.manager.register_agent(agent)

        with self.assertRaisesRegex(ValueError, "already belongs"):
            self.manager.reassign_agent(
                agent.agent_id,
                self.division.division_id,
            )

        self.assertTrue(self.division.has_agent(agent.agent_id))

    def test_rolls_back_reassignment_when_metadata_update_fails(self):
        agent = StubAgent(
            "Test Agent",
            "Testing",
            division_id=self.division.division_id,
        )
        self.manager.register_agent(agent)

        target = BaseDivision(
            division_id="content_development",
            name="Content Development",
        )
        self.division_registry.register(target)

        agent._update_organization = Mock(
            side_effect=RuntimeError("Metadata update failed.")
        )

        with self.assertRaisesRegex(RuntimeError, "Metadata update failed"):
            self.manager.reassign_agent(
                agent.agent_id,
                target.division_id,
            )

        self.assertTrue(self.division.has_agent(agent.agent_id))
        self.assertFalse(target.has_agent(agent.agent_id))
        self.assertEqual(agent.division_id, self.division.division_id)

    def test_unregisters_agent_and_cleans_up_division_membership(self):
        agent = StubAgent(
            "Test Agent",
            "Testing",
            division_id=self.division.division_id,
        )
        self.manager.register_agent(agent)

        removed = self.manager.unregister_agent(agent.agent_id)

        self.assertIs(removed, agent)
        self.assertIsNone(self.agent_registry.get(agent.agent_id))
        self.assertFalse(self.division.has_agent(agent.agent_id))
        self.assertIsNone(agent.division_id)
        self.assertIsNone(agent.manager_agent_id)

    def test_unregisters_agent_and_cleans_up_model_configuration(self):
        configuration_manager = AgentConfigurationManager(
            agent_registry=self.agent_registry,
        )
        manager = AgentLifecycleManager(
            division_registry=self.division_registry,
            configuration_manager=configuration_manager,
        )
        agent = StubAgent("Configured Agent", "Testing")
        manager.register_agent(agent)

        manager.unregister_agent(agent.agent_id)

        self.assertIsNone(self.agent_registry.get(agent.agent_id))
        self.assertNotIn(
            agent.agent_id,
            configuration_manager.configuration_registry.list_configurations(),
        )

    def test_rejects_unregistering_agent_with_direct_reports(self):
        manager_agent = StubAgent("Manager", "Management")
        report = StubAgent(
            "Specialist",
            "Execution",
            manager_agent_id=manager_agent.agent_id,
        )
        self.manager.register_agent(manager_agent)
        self.manager.register_agent(report)

        with self.assertRaisesRegex(ValueError, "direct reports"):
            self.manager.unregister_agent(manager_agent.agent_id)

        self.assertIs(
            self.agent_registry.get(manager_agent.agent_id),
            manager_agent,
        )

    def test_unregisters_division_head_and_releases_designation(self):
        agent = StubAgent(
            "Division Head",
            "Management",
            division_id=self.division.division_id,
        )
        self.manager.register_agent(agent)
        self.manager.set_division_head(
            self.division.division_id,
            agent.agent_id,
        )

        self.manager.unregister_agent(agent.agent_id)

        self.assertIsNone(self.division.division_head_agent_id)
        self.assertFalse(self.division.has_agent(agent.agent_id))
        self.assertIsNone(self.agent_registry.get(agent.agent_id))

    def test_rolls_back_unregister_when_configuration_removal_fails(self):
        configuration_manager = AgentConfigurationManager(
            agent_registry=self.agent_registry,
        )
        manager = AgentLifecycleManager(
            division_registry=self.division_registry,
            configuration_manager=configuration_manager,
        )
        agent = StubAgent(
            "Configured Agent",
            "Testing",
            division_id=self.division.division_id,
        )
        manager.register_agent(agent)

        original_configuration = (
            configuration_manager.get_configuration(agent.agent_id)
        )
        configuration_registry = (
            configuration_manager.configuration_registry
        )
        original_unregister = configuration_registry.unregister

        def remove_then_fail(agent_id):
            original_unregister(agent_id)
            raise RuntimeError("Configuration removal failed.")

        configuration_registry.unregister = Mock(
            side_effect=remove_then_fail
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Configuration removal failed",
        ):
            manager.unregister_agent(agent.agent_id)

        self.assertIs(
            self.agent_registry.get(agent.agent_id),
            agent,
        )
        self.assertIn(
            agent.agent_id,
            configuration_registry.list_configurations(),
        )
        self.assertIs(
            configuration_registry.get(agent.agent_id),
            original_configuration,
        )
        self.assertTrue(self.division.has_agent(agent.agent_id))
        self.assertEqual(agent.division_id, self.division.division_id)

    def test_rejects_unregistering_agent_with_inconsistent_membership(self):
        agent = StubAgent(
            "Test Agent",
            "Testing",
            division_id=self.division.division_id,
        )
        self.agent_registry.register(agent)

        with self.assertRaisesRegex(ValueError, "inconsistent"):
            self.manager.unregister_agent(agent.agent_id)

        self.assertIs(
            self.agent_registry.get(agent.agent_id),
            agent,
        )

    def test_validates_consistent_organization(self):
        manager_agent = StubAgent(
            "Manager",
            "Management",
            division_id=self.division.division_id,
        )
        specialist = StubAgent(
            "Specialist",
            "Execution",
            division_id=self.division.division_id,
            manager_agent_id=manager_agent.agent_id,
        )

        self.manager.register_agent(manager_agent)
        self.manager.register_agent(specialist)
        self.manager.set_division_head(
            self.division.division_id,
            manager_agent.agent_id,
        )

        self.assertIsNone(self.manager.validate_organization())

    def test_rejects_agent_division_metadata_without_membership(self):
        agent = StubAgent(
            "Unassigned Agent",
            "Testing",
            division_id=self.division.division_id,
        )
        self.agent_registry.register(agent)

        with self.assertRaisesRegex(ValueError, "without membership"):
            self.manager.validate_organization()

    def test_rejects_division_membership_without_agent_metadata(self):
        agent = StubAgent("Unassigned Agent", "Testing")
        self.agent_registry.register(agent)
        self.division.assign_agent(agent.agent_id)

        with self.assertRaisesRegex(ValueError, "without matching metadata"):
            self.manager.validate_organization()

    def test_rejects_agent_with_unknown_manager_reference(self):
        unknown_manager = StubAgent("Unknown Manager", "Management")
        agent = StubAgent(
            "Specialist",
            "Execution",
            manager_agent_id=unknown_manager.agent_id,
        )
        self.agent_registry.register(agent)

        with self.assertRaisesRegex(ValueError, "unknown Manager"):
            self.manager.validate_organization()

    def test_rejects_circular_reporting_relationships(self):
        first = StubAgent("First", "Management")
        second = StubAgent("Second", "Management")
        self.agent_registry.register(first)
        self.agent_registry.register(second)

        first.manager_agent_id = second.agent_id
        second.manager_agent_id = first.agent_id

        with self.assertRaisesRegex(ValueError, "Circular reporting"):
            self.manager.validate_organization()

    def test_rejects_agent_membership_in_multiple_divisions(self):
        second_division = BaseDivision(
            division_id="business_operations",
            name="Business Operations",
        )
        self.division_registry.register(second_division)

        agent = StubAgent(
            "Shared Agent",
            "Testing",
            division_id=self.division.division_id,
        )
        self.manager.register_agent(agent)
        second_division.assign_agent(agent.agent_id)

        with self.assertRaisesRegex(ValueError, "multiple Divisions"):
            self.manager.validate_organization()


    def _create_hierarchy_lifecycle(self):
        organization_registry = OrganizationRegistry()
        organization = BaseOrganization(name="Test Organization")
        organization_registry.register(organization)

        department_registry = DepartmentRegistry(
            organization_registry,
            self.division_registry,
        )
        department = BaseDepartment(
            organization_id=organization.organization_id,
            name="Engineering",
        )
        department_registry.register(department)
        department_registry.assign_division(
            department.department_id,
            self.division.division_id,
        )

        hierarchy_manager = OrganizationHierarchyManager(
            organization_registry,
            department_registry,
            self.division_registry,
            self.agent_registry,
        )
        lifecycle_manager = AgentLifecycleManager(
            agent_registry=self.agent_registry,
            division_registry=self.division_registry,
            organization_hierarchy_manager=hierarchy_manager,
        )

        return department_registry, department, hierarchy_manager, lifecycle_manager

    def test_rejects_removing_department_head_from_assigned_division(self):
        _, department, hierarchy, lifecycle = (
            self._create_hierarchy_lifecycle()
        )
        agent = StubAgent(
            "Department Head",
            "Engineering Management",
            division_id=self.division.division_id,
        )
        lifecycle.register_agent(agent)
        hierarchy.set_department_head(
            department.department_id,
            agent.agent_id,
        )

        with self.assertRaisesRegex(ValueError, "Department Head must remain"):
            lifecycle.remove_agent_from_division(
                agent.agent_id,
                self.division.division_id,
            )

        self.assertTrue(self.division.has_agent(agent.agent_id))
        self.assertEqual(agent.division_id, self.division.division_id)

    def test_rejects_reassigning_department_head_outside_assigned_divisions(self):
        department_registry, department, hierarchy, lifecycle = (
            self._create_hierarchy_lifecycle()
        )
        agent = StubAgent(
            "Department Head",
            "Engineering Management",
            division_id=self.division.division_id,
        )
        lifecycle.register_agent(agent)
        hierarchy.set_department_head(
            department.department_id,
            agent.agent_id,
        )

        target = BaseDivision(
            division_id="business_operations",
            name="Business Operations",
        )
        self.division_registry.register(target)

        other_department = BaseDepartment(
            organization_id=department.organization_id,
            name="Business Operations",
        )
        department_registry.register(other_department)
        department_registry.assign_division(
            other_department.department_id,
            target.division_id,
        )

        with self.assertRaisesRegex(ValueError, "Department Head must remain"):
            lifecycle.reassign_agent(agent.agent_id, target.division_id)

        self.assertTrue(self.division.has_agent(agent.agent_id))
        self.assertFalse(target.has_agent(agent.agent_id))
        self.assertEqual(agent.division_id, self.division.division_id)

    def test_allows_department_head_reassignment_within_assigned_divisions(self):
        department_registry, department, hierarchy, lifecycle = (
            self._create_hierarchy_lifecycle()
        )
        target = BaseDivision(
            division_id="engineering_platform",
            name="Engineering Platform",
        )
        self.division_registry.register(target)
        department_registry.assign_division(
            department.department_id,
            target.division_id,
        )

        agent = StubAgent(
            "Department Head",
            "Engineering Management",
            division_id=self.division.division_id,
        )
        lifecycle.register_agent(agent)
        hierarchy.set_department_head(
            department.department_id,
            agent.agent_id,
        )

        lifecycle.reassign_agent(agent.agent_id, target.division_id)

        self.assertFalse(self.division.has_agent(agent.agent_id))
        self.assertTrue(target.has_agent(agent.agent_id))
        self.assertEqual(agent.division_id, target.division_id)
        hierarchy.validate_hierarchy()

    def test_validate_organization_includes_hierarchy_validation(self):
        _, department, hierarchy, lifecycle = (
            self._create_hierarchy_lifecycle()
        )
        unknown_agent = StubAgent("Unknown Head", "Management")
        department._set_department_head_agent_id(unknown_agent.agent_id)

        with self.assertRaisesRegex(ValueError, "unknown Department Head"):
            lifecycle.validate_organization()

    def test_rejects_different_division_registry_from_hierarchy_manager(self):
        organization_registry = OrganizationRegistry()
        department_registry = DepartmentRegistry(
            organization_registry,
            self.division_registry,
        )
        hierarchy_manager = OrganizationHierarchyManager(
            organization_registry,
            department_registry,
            self.division_registry,
            self.agent_registry,
        )

        with self.assertRaisesRegex(ValueError, "same Division registry"):
            AgentLifecycleManager(
                agent_registry=self.agent_registry,
                division_registry=DivisionRegistry(),
                organization_hierarchy_manager=hierarchy_manager,
            )

    def test_rejects_unregistering_organization_ceo(self):
        organization_registry = OrganizationRegistry()
        department_registry = DepartmentRegistry(
            organization_registry,
            self.division_registry,
        )
        organization = BaseOrganization(name="Test Organization")
        organization_registry.register(organization)

        hierarchy_manager = OrganizationHierarchyManager(
            organization_registry,
            department_registry,
            self.division_registry,
            self.agent_registry,
        )
        lifecycle_manager = AgentLifecycleManager(
            agent_registry=self.agent_registry,
            division_registry=self.division_registry,
            organization_hierarchy_manager=hierarchy_manager,
        )

        agent = StubAgent("CEO", "Executive")
        lifecycle_manager.register_agent(agent)
        hierarchy_manager.set_ceo(
            organization.organization_id,
            agent.agent_id,
        )

        with self.assertRaisesRegex(ValueError, "Organization CEO"):
            lifecycle_manager.unregister_agent(agent.agent_id)

        self.assertIs(self.agent_registry.get(agent.agent_id), agent)

    def test_rejects_unregistering_department_head(self):
        organization_registry = OrganizationRegistry()
        department_registry = DepartmentRegistry(
            organization_registry,
            self.division_registry,
        )
        organization = BaseOrganization(name="Test Organization")
        organization_registry.register(organization)

        department = BaseDepartment(
            organization_id=organization.organization_id,
            name="Engineering",
        )
        department_registry.register(department)
        department_registry.assign_division(
            department.department_id,
            self.division.division_id,
        )

        hierarchy_manager = OrganizationHierarchyManager(
            organization_registry,
            department_registry,
            self.division_registry,
            self.agent_registry,
        )
        lifecycle_manager = AgentLifecycleManager(
            agent_registry=self.agent_registry,
            division_registry=self.division_registry,
            organization_hierarchy_manager=hierarchy_manager,
        )

        agent = StubAgent(
            "Department Head",
            "Engineering Management",
            division_id=self.division.division_id,
        )
        lifecycle_manager.register_agent(agent)
        hierarchy_manager.set_department_head(
            department.department_id,
            agent.agent_id,
        )

        with self.assertRaisesRegex(ValueError, "Department Head"):
            lifecycle_manager.unregister_agent(agent.agent_id)

        self.assertIs(self.agent_registry.get(agent.agent_id), agent)
        self.assertTrue(self.division.has_agent(agent.agent_id))


if __name__ == "__main__":
    unittest.main()
