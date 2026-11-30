"""Test the DepartmentRegistry."""

import unittest
from uuid import uuid4

from app.departments.base_department import BaseDepartment
from app.departments.department_registry import DepartmentRegistry
from app.divisions.base_division import BaseDivision
from app.divisions.division_registry import DivisionRegistry
from app.organizations.base_organization import BaseOrganization
from app.organizations.organization_registry import OrganizationRegistry


class TestDepartmentRegistry(unittest.TestCase):
    def setUp(self):
        self.organization_registry = OrganizationRegistry()
        self.organization = BaseOrganization(name="Acme")
        self.organization_registry.register(self.organization)

        self.division_registry = DivisionRegistry()
        self.registry = DepartmentRegistry(
            self.organization_registry,
            self.division_registry,
        )

        self.department = BaseDepartment(
            organization_id=self.organization.organization_id,
            name="Marketing",
        )

    def test_accepts_organization_registry(self):
        self.assertIsInstance(self.registry, DepartmentRegistry)

    def test_rejects_invalid_organization_registry(self):
        with self.assertRaises(TypeError):
            DepartmentRegistry(None)

    def test_registers_and_retrieves_department(self):
        self.registry.register(self.department)

        self.assertIs(
            self.registry.get(self.department.department_id),
            self.department,
        )

    def test_rejects_non_department(self):
        with self.assertRaises(TypeError):
            self.registry.register("invalid")

    def test_rejects_duplicate_department_id(self):
        self.registry.register(self.department)

        duplicate = BaseDepartment(
            organization_id=self.organization.organization_id,
            name="Sales",
            department_id=self.department.department_id,
        )

        with self.assertRaises(ValueError):
            self.registry.register(duplicate)

    def test_rejects_unregistered_organization(self):
        department = BaseDepartment(
            organization_id=str(uuid4()),
            name="Marketing",
        )

        with self.assertRaises(ValueError):
            self.registry.register(department)

    def test_get_unknown_department_returns_none(self):
        self.assertIsNone(self.registry.get(str(uuid4())))

    def test_lists_departments(self):
        self.registry.register(self.department)

        self.assertEqual(
            self.registry.list_departments(),
            [self.department],
        )

    def test_filters_departments_by_organization(self):
        self.registry.register(self.department)

        other_organization = BaseOrganization(name="Other")
        self.organization_registry.register(other_organization)

        other_department = BaseDepartment(
            organization_id=other_organization.organization_id,
            name="Marketing",
        )
        self.registry.register(other_department)

        self.assertEqual(
            self.registry.list_departments(
                self.organization.organization_id
            ),
            [self.department],
        )

    def test_assigns_and_lists_department_divisions(self):
        self.registry.register(self.department)

        division = BaseDivision(
            division_id="marketing_operations",
            name="Marketing Operations",
        )
        self.division_registry.register(division)

        self.registry.assign_division(
            self.department.department_id,
            division.division_id,
        )

        self.assertEqual(
            self.registry.list_divisions(self.department.department_id),
            [division.division_id],
        )

    def test_rejects_assigning_unregistered_division(self):
        self.registry.register(self.department)

        with self.assertRaisesRegex(ValueError, "not registered"):
            self.registry.assign_division(
                self.department.department_id,
                "unknown_division",
            )

    def test_rejects_assigning_division_to_multiple_departments(self):
        self.registry.register(self.department)

        second_department = BaseDepartment(
            organization_id=self.organization.organization_id,
            name="Sales",
        )
        self.registry.register(second_department)

        division = BaseDivision(
            division_id="shared_operations",
            name="Shared Operations",
        )
        self.division_registry.register(division)

        self.registry.assign_division(
            self.department.department_id,
            division.division_id,
        )

        with self.assertRaisesRegex(ValueError, "already assigned"):
            self.registry.assign_division(
                second_department.department_id,
                division.division_id,
            )

    def test_prevents_department_unregistration_with_division(self):
        self.registry.register(self.department)

        division = BaseDivision(
            division_id="marketing_operations",
            name="Marketing Operations",
        )
        self.division_registry.register(division)
        self.registry.assign_division(
            self.department.department_id,
            division.division_id,
        )

        with self.assertRaisesRegex(ValueError, "registered Divisions"):
            self.registry.unregister(self.department.department_id)

    def test_unregisters_division_and_removes_department_link(self):
        self.registry.register(self.department)

        division = BaseDivision(
            division_id="marketing_operations",
            name="Marketing Operations",
        )
        self.division_registry.register(division)
        self.registry.assign_division(
            self.department.department_id,
            division.division_id,
        )

        removed = self.registry.unregister_division(
            self.department.department_id,
            division.division_id,
        )

        self.assertIs(removed, division)
        self.assertIsNone(
            self.division_registry.get(division.division_id)
        )
        self.assertEqual(
            self.registry.list_divisions(self.department.department_id),
            [],
        )

    def test_preserves_department_link_when_division_has_agents(self):
        self.registry.register(self.department)

        division = BaseDivision(
            division_id="marketing_operations",
            name="Marketing Operations",
        )
        division.assign_agent(str(uuid4()))
        self.division_registry.register(division)
        self.registry.assign_division(
            self.department.department_id,
            division.division_id,
        )

        with self.assertRaisesRegex(ValueError, "registered Agents"):
            self.registry.unregister_division(
                self.department.department_id,
                division.division_id,
            )

        self.assertEqual(
            self.registry.list_divisions(self.department.department_id),
            [division.division_id],
        )

    def test_unregisters_department(self):
        self.registry.register(self.department)

        self.assertIs(
            self.registry.unregister(self.department.department_id),
            self.department,
        )
        self.assertIsNone(
            self.registry.get(self.department.department_id)
        )

    def test_unregister_unknown_department_returns_none(self):
        self.assertIsNone(self.registry.unregister(str(uuid4())))

    def test_rejects_invalid_department_id(self):
        with self.assertRaises(TypeError):
            self.registry.get(123)

        with self.assertRaises(ValueError):
            self.registry.get(" ")


    def test_prevents_unregistering_organization_with_departments(self):
        self.registry.register(self.department)

        with self.assertRaises(ValueError):
            self.organization_registry.unregister(
                self.organization.organization_id
            )

        self.assertIsNotNone(
            self.organization_registry.get(self.organization.organization_id)
        )

    def test_allows_unregistering_organization_after_departments_removed(self):
        self.registry.register(self.department)
        self.registry.unregister(self.department.department_id)

        removed = self.organization_registry.unregister(
            self.organization.organization_id
        )

        self.assertIs(removed, self.organization)

    def test_checks_departments_across_multiple_registries(self):
        second_registry = DepartmentRegistry(self.organization_registry)

        self.registry.register(self.department)

        second_department = BaseDepartment(
            organization_id=self.organization.organization_id,
            name="Sales",
        )
        second_registry.register(second_department)

        self.registry.unregister(self.department.department_id)

        with self.assertRaises(ValueError):
            self.organization_registry.unregister(
                self.organization.organization_id
            )

        second_registry.unregister(second_department.department_id)

        self.assertIs(
            self.organization_registry.unregister(
                self.organization.organization_id
            ),
            self.organization,
        )

if __name__ == "__main__":
    unittest.main()
