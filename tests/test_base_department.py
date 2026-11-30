"""Test the BaseDepartment entity."""

import unittest
from uuid import uuid4

from app.departments.base_department import BaseDepartment


class TestBaseDepartment(unittest.TestCase):
    def setUp(self):
        self.organization_id = str(uuid4())

    def test_generates_department_uuid(self):
        department = BaseDepartment(
            organization_id=self.organization_id,
            name="Marketing",
        )

        self.assertEqual(len(department.department_id), 36)

    def test_accepts_valid_metadata(self):
        department = BaseDepartment(
            organization_id=self.organization_id,
            name="  Marketing  ",
            description="  Marketing operations  ",
        )

        self.assertEqual(department.name, "Marketing")
        self.assertEqual(department.description, "Marketing operations")
        self.assertEqual(department.organization_id, self.organization_id)
        self.assertIsNone(department.department_head_agent_id)

    def test_accepts_department_head(self):
        agent_id = str(uuid4())
        department = BaseDepartment(
            organization_id=self.organization_id,
            name="Marketing",
            department_head_agent_id=agent_id,
        )

        self.assertEqual(department.department_head_agent_id, agent_id)

    def test_preserves_department_id(self):
        department_id = str(uuid4())
        department = BaseDepartment(
            organization_id=self.organization_id,
            name="Marketing",
            department_id=department_id,
        )

        self.assertEqual(department.department_id, department_id)

    def test_allows_same_name_for_separate_departments(self):
        first = BaseDepartment(self.organization_id, "Marketing")
        second = BaseDepartment(self.organization_id, "Marketing")

        self.assertNotEqual(first.department_id, second.department_id)

    def test_rejects_non_v4_organization_id(self):
        with self.assertRaises(ValueError):
            BaseDepartment(
                "00000000-0000-1000-8000-000000000000",
                "Marketing",
            )

    def test_rejects_non_v4_department_id(self):
        with self.assertRaises(ValueError):
            BaseDepartment(
                self.organization_id,
                "Marketing",
                department_id="00000000-0000-1000-8000-000000000000",
            )

    def test_rejects_non_v4_department_head_id(self):
        with self.assertRaises(ValueError):
            BaseDepartment(
                self.organization_id,
                "Marketing",
                department_head_agent_id="00000000-0000-1000-8000-000000000000",
            )

    def test_normalizes_department_identifiers(self):
        department = BaseDepartment(
            self.organization_id.upper(),
            "Marketing",
            department_id="12345678-1234-4234-8234-123456789ABC",
        )

        self.assertEqual(
            department.organization_id,
            self.organization_id,
        )
        self.assertEqual(
            department.department_id,
            "12345678-1234-4234-8234-123456789abc",
        )

    def test_rejects_invalid_organization_id(self):
        with self.assertRaises(ValueError):
            BaseDepartment("invalid", "Marketing")

    def test_rejects_invalid_department_id(self):
        with self.assertRaises(ValueError):
            BaseDepartment(
                self.organization_id,
                "Marketing",
                department_id="invalid",
            )

    def test_rejects_invalid_department_head_id(self):
        with self.assertRaises(ValueError):
            BaseDepartment(
                self.organization_id,
                "Marketing",
                department_head_agent_id="invalid",
            )

    def test_rejects_empty_name(self):
        with self.assertRaises(ValueError):
            BaseDepartment(self.organization_id, " ")

    def test_rejects_non_string_description(self):
        with self.assertRaises(TypeError):
            BaseDepartment(
                self.organization_id,
                "Marketing",
                description=123,
            )


if __name__ == "__main__":
    unittest.main()
