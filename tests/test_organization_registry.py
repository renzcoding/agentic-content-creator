"""Test OrganizationRegistry."""

import unittest

from app.organizations.base_organization import BaseOrganization
from app.organizations.organization_registry import OrganizationRegistry


class TestOrganizationRegistry(unittest.TestCase):
    def setUp(self):
        self.registry = OrganizationRegistry()
        self.organization = BaseOrganization(name="Example Organization")

    def test_registers_and_retrieves_organization(self):
        self.registry.register(self.organization)

        self.assertIs(
            self.registry.get(self.organization.organization_id),
            self.organization,
        )

    def test_rejects_duplicate_organization_id(self):
        self.registry.register(self.organization)

        duplicate = BaseOrganization(
            name="Duplicate Organization",
            organization_id=self.organization.organization_id,
        )

        with self.assertRaises(ValueError):
            self.registry.register(duplicate)

    def test_rejects_non_organization_registration(self):
        with self.assertRaises(TypeError):
            self.registry.register("invalid")

    def test_returns_none_for_unknown_organization(self):
        self.assertIsNone(
            self.registry.get("12345678-1234-4234-8234-123456789abc")
        )

    def test_lists_registered_organizations(self):
        self.registry.register(self.organization)

        self.assertEqual(
            self.registry.list_organizations(),
            [self.organization],
        )

    def test_returns_empty_list_when_registry_is_empty(self):
        self.assertEqual(self.registry.list_organizations(), [])

    def test_unregisters_organization(self):
        self.registry.register(self.organization)

        result = self.registry.unregister(
            self.organization.organization_id
        )

        self.assertIs(result, self.organization)
        self.assertIsNone(
            self.registry.get(self.organization.organization_id)
        )

    def test_returns_none_when_unregistering_unknown_organization(self):
        self.assertIsNone(
            self.registry.unregister(
                "12345678-1234-4234-8234-123456789abc"
            )
        )

    def test_rejects_non_string_organization_id(self):
        with self.assertRaises(TypeError):
            self.registry.get(123)

    def test_rejects_empty_organization_id(self):
        with self.assertRaises(ValueError):
            self.registry.get(" ")


if __name__ == "__main__":
    unittest.main()
