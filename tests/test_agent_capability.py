import unittest
from uuid import UUID

from app.tasks.agent_capability import AgentCapability


class TestAgentCapability(unittest.TestCase):
    def test_initializes_with_default_values(self):
        capability = AgentCapability("Content Writing")

        self.assertEqual(capability.name, "Content Writing")
        self.assertEqual(capability.description, "")
        self.assertEqual(capability.identifier, "content_writing")

    def test_generates_uuid_v4(self):
        capability = AgentCapability("Research")

        parsed_id = UUID(capability.capability_id)

        self.assertEqual(parsed_id.version, 4)

    def test_accepts_existing_uuid_v4(self):
        expected_id = "550e8400-e29b-41d4-a716-446655440000"

        capability = AgentCapability(
            "Research",
            capability_id=expected_id,
        )

        self.assertEqual(capability.capability_id, expected_id)

    def test_normalizes_name_and_description(self):
        capability = AgentCapability(
            "  Content Writing  ",
            "  Create content  ",
        )

        self.assertEqual(capability.name, "Content Writing")
        self.assertEqual(capability.description, "Create content")

    def test_identifier_is_lowercase(self):
        capability = AgentCapability("Content Research")

        self.assertEqual(capability.identifier, "content_research")

    def test_identifier_normalizes_repeated_spaces_and_punctuation(self):
        capability = AgentCapability("  Content  Writing & SEO!  ")

        self.assertEqual(capability.identifier, "content_writing_seo")

    def test_rejects_invalid_name_type(self):
        with self.assertRaises(TypeError):
            AgentCapability(123)

    def test_rejects_empty_name(self):
        with self.assertRaises(ValueError):
            AgentCapability("   ")

    def test_rejects_invalid_description_type(self):
        with self.assertRaises(TypeError):
            AgentCapability("Research", description=123)

    def test_rejects_invalid_capability_id_type(self):
        with self.assertRaises(TypeError):
            AgentCapability("Research", capability_id=123)

    def test_rejects_invalid_uuid(self):
        with self.assertRaises(ValueError):
            AgentCapability("Research", capability_id="invalid-uuid")

    def test_rejects_non_v4_uuid(self):
        with self.assertRaises(ValueError):
            AgentCapability(
                "Research",
                capability_id="550e8400-e29b-11d4-a716-446655440000",
            )

    def test_capability_id_is_read_only(self):
        capability = AgentCapability("Research")

        with self.assertRaises(AttributeError):
            capability.capability_id = "new-id"


if __name__ == "__main__":
    unittest.main()
