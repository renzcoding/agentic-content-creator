"""Test organizational leadership assignment and hierarchy validation."""

import unittest
import uuid

from app.agents.base_agent import BaseAgent
from app.core.agent_registry import AgentRegistry
from app.departments.base_department import BaseDepartment
from app.departments.department_registry import DepartmentRegistry
from app.divisions.base_division import BaseDivision
from app.divisions.division_registry import DivisionRegistry
from app.organizations.base_organization import BaseOrganization
from app.organizations.organization_registry import OrganizationRegistry
from app.services.organization_hierarchy import OrganizationHierarchyManager


class TestAgent(BaseAgent):
    """Provide a concrete Agent implementation for hierarchy tests."""

    def run(self, task):
        """Return a simple test result."""
        return task


class TestOrganizationHierarchyManager(unittest.TestCase):
    """Test Organization CEO and Department Head management."""

    def setUp(self):
        self.organization_registry = OrganizationRegistry()
        self.division_registry = DivisionRegistry()
        self.department_registry = DepartmentRegistry(
            self.organization_registry,
            self.division_registry,
        )
        self.agent_registry = AgentRegistry()

        self.manager = OrganizationHierarchyManager(
            self.organization_registry,
            self.department_registry,
            self.division_registry,
            self.agent_registry,
        )

        self.organization = BaseOrganization(name="Test Organization")
        self.organization_registry.register(self.organization)

        self.department = BaseDepartment(
            organization_id=self.organization.organization_id,
            name="Engineering",
        )
        self.department_registry.register(self.department)

        self.division = BaseDivision(
            division_id="engineering",
            name="Engineering Division",
        )
        self.division_registry.register(self.division)
        self.department_registry.assign_division(
            self.department.department_id,
            self.division.division_id,
        )

        self.agent = TestAgent(
            name="Engineering Head",
            role="Engineering management",
        )
        self.agent_registry.register(self.agent)

        self.division.assign_agent(self.agent.agent_id)

    def test_initializes_with_valid_dependencies(self):
        self.assertIs(
            self.manager.organization_registry,
            self.organization_registry,
        )

    def test_rejects_invalid_registry_dependency(self):
        with self.assertRaisesRegex(TypeError, "Organization registry"):
            OrganizationHierarchyManager(
                object(),
                self.department_registry,
                self.division_registry,
                self.agent_registry,
            )

    def test_rejects_mismatched_division_registry(self):
        another_division_registry = DivisionRegistry()

        with self.assertRaisesRegex(ValueError, "must use"):
            OrganizationHierarchyManager(
                self.organization_registry,
                self.department_registry,
                another_division_registry,
                self.agent_registry,
            )

    def test_assigns_registered_agent_as_ceo(self):
        self.manager.set_ceo(
            self.organization.organization_id,
            self.agent.agent_id,
        )

        self.assertEqual(
            self.organization.ceo_agent_id,
            self.agent.agent_id,
        )

    def test_clears_ceo_assignment(self):
        self.manager.set_ceo(
            self.organization.organization_id,
            self.agent.agent_id,
        )

        self.manager.set_ceo(
            self.organization.organization_id,
            None,
        )

        self.assertIsNone(self.organization.ceo_agent_id)

    def test_rejects_unknown_organization_for_ceo(self):
        with self.assertRaisesRegex(ValueError, "not registered"):
            self.manager.set_ceo(str(uuid.uuid4()), self.agent.agent_id)

    def test_rejects_unknown_ceo_agent(self):
        with self.assertRaisesRegex(ValueError, "not registered"):
            self.manager.set_ceo(
                self.organization.organization_id,
                str(uuid.uuid4()),
            )

        self.assertIsNone(self.organization.ceo_agent_id)

    def test_assigns_department_head_from_assigned_division(self):
        self.manager.set_department_head(
            self.department.department_id,
            self.agent.agent_id,
        )

        self.assertEqual(
            self.department.department_head_agent_id,
            self.agent.agent_id,
        )

    def test_clears_department_head_assignment(self):
        self.manager.set_department_head(
            self.department.department_id,
            self.agent.agent_id,
        )

        self.manager.set_department_head(
            self.department.department_id,
            None,
        )

        self.assertIsNone(self.department.department_head_agent_id)

    def test_rejects_unknown_department(self):
        with self.assertRaisesRegex(ValueError, "not registered"):
            self.manager.set_department_head(
                str(uuid.uuid4()),
                self.agent.agent_id,
            )

    def test_rejects_unknown_department_head_agent(self):
        with self.assertRaisesRegex(ValueError, "not registered"):
            self.manager.set_department_head(
                self.department.department_id,
                str(uuid.uuid4()),
            )

        self.assertIsNone(self.department.department_head_agent_id)

    def test_rejects_agent_outside_department_divisions(self):
        another_agent = TestAgent(
            name="External Agent",
            role="External role",
        )
        self.agent_registry.register(another_agent)

        with self.assertRaisesRegex(ValueError, "must belong"):
            self.manager.set_department_head(
                self.department.department_id,
                another_agent.agent_id,
            )

        self.assertIsNone(self.department.department_head_agent_id)

    def test_validates_valid_hierarchy(self):
        self.manager.set_ceo(
            self.organization.organization_id,
            self.agent.agent_id,
        )
        self.manager.set_department_head(
            self.department.department_id,
            self.agent.agent_id,
        )

        self.manager.validate_hierarchy()

    def test_rejects_unknown_ceo_reference_during_validation(self):
        self.organization._set_ceo_agent_id(str(uuid.uuid4()))

        with self.assertRaisesRegex(ValueError, "unknown CEO"):
            self.manager.validate_hierarchy()

    def test_rejects_unknown_department_head_reference(self):
        self.department._set_department_head_agent_id(str(uuid.uuid4()))

        with self.assertRaisesRegex(ValueError, "unknown Department Head"):
            self.manager.validate_hierarchy()

    def test_rejects_department_head_outside_assigned_divisions(self):
        another_agent = TestAgent(
            name="Another Agent",
            role="Another role",
        )
        self.agent_registry.register(another_agent)

        self.department._set_department_head_agent_id(
            another_agent.agent_id
        )

        with self.assertRaisesRegex(ValueError, "outside its assigned"):
            self.manager.validate_hierarchy()

    def test_validates_department_organization_reference(self):
        self.department._organization_id = str(uuid.uuid4())

        with self.assertRaisesRegex(ValueError, "unregistered Organization"):
            self.manager.validate_hierarchy()


    def test_blocks_unregistration_of_organization_ceo(self):
        self.manager.set_ceo(
            self.organization.organization_id,
            self.agent.agent_id,
        )

        with self.assertRaisesRegex(ValueError, "Organization CEO"):
            self.manager.validate_agent_unregistration(self.agent.agent_id)

    def test_blocks_unregistration_of_department_head(self):
        self.manager.set_department_head(
            self.department.department_id,
            self.agent.agent_id,
        )

        with self.assertRaisesRegex(ValueError, "Department Head"):
            self.manager.validate_agent_unregistration(self.agent.agent_id)

    def test_allows_unregistration_without_leadership_assignment(self):
        self.manager.validate_agent_unregistration(self.agent.agent_id)


if __name__ == "__main__":
    unittest.main()
