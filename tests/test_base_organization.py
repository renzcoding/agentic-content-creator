"""Test the BaseOrganization entity."""

import unittest
from uuid import UUID

from app.organizations.base_organization import BaseOrganization


class TestBaseOrganization(unittest.TestCase):
    def test_generates_permanent_uuid_v4(self):
        organization = BaseOrganization(name="Example Organization")

        self.assertEqual(
            str(UUID(organization.organization_id, version=4)),
            organization.organization_id,
        )

    def test_accepts_valid_organization_metadata(self):
        organization = BaseOrganization(
            name="  Example Organization  ",
            description="  Example description  ",
        )

        self.assertEqual(organization.name, "Example Organization")
        self.assertEqual(organization.description, "Example description")
        self.assertIsNone(organization.ceo_agent_id)

    def test_preserves_supplied_organization_id(self):
        organization_id = "12345678-1234-4234-8234-123456789abc"
        organization = BaseOrganization(
            name="Example Organization",
            organization_id=organization_id,
        )

        self.assertEqual(organization.organization_id, organization_id)

    def test_accepts_valid_ceo_agent_id(self):
        agent_id = "12345678-1234-4234-8234-123456789abc"
        organization = BaseOrganization(
            name="Example Organization",
            ceo_agent_id=agent_id,
        )

        self.assertEqual(organization.ceo_agent_id, agent_id)

    def test_rejects_empty_name(self):
        with self.assertRaises(ValueError):
            BaseOrganization(name=" ")

    def test_rejects_non_string_name(self):
        with self.assertRaises(ValueError):
            BaseOrganization(name=123)

    def test_rejects_non_string_description(self):
        with self.assertRaises(TypeError):
            BaseOrganization(
                name="Example Organization",
                description=123,
            )

    def test_rejects_invalid_organization_id(self):
        with self.assertRaises(ValueError):
            BaseOrganization(
                name="Example Organization",
                organization_id="invalid",
            )

    def test_rejects_non_v4_organization_id(self):
        with self.assertRaises(ValueError):
            BaseOrganization(
                name="Example Organization",
                organization_id="00000000-0000-1000-8000-000000000000",
            )

    def test_rejects_non_v4_ceo_agent_id(self):
        with self.assertRaises(ValueError):
            BaseOrganization(
                name="Example Organization",
                ceo_agent_id="00000000-0000-1000-8000-000000000000",
            )

    def test_normalizes_organization_and_ceo_ids(self):
        organization = BaseOrganization(
            name="Example Organization",
            organization_id="12345678-1234-4234-8234-123456789ABC",
            ceo_agent_id="12345678-1234-4234-8234-123456789ABC",
        )

        self.assertEqual(
            organization.organization_id,
            "12345678-1234-4234-8234-123456789abc",
        )
        self.assertEqual(
            organization.ceo_agent_id,
            "12345678-1234-4234-8234-123456789abc",
        )

    def test_rejects_invalid_ceo_agent_id(self):
        with self.assertRaises(ValueError):
            BaseOrganization(
                name="Example Organization",
                ceo_agent_id="invalid",
            )


if __name__ == "__main__":
    unittest.main()
