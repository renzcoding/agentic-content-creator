import unittest
import uuid
from unittest.mock import Mock

from app.agents.base_agent import BaseAgent
from app.memory.base_memory import BaseMemory
from app.services.llm.agent_model_configuration import AgentModelConfiguration


class ExampleAgent(BaseAgent):
    """Provide a concrete agent for testing the base interface."""

    def run(self, task: str) -> str:
        """Return the received task."""
        return task


class TestBaseAgent(unittest.TestCase):
    """Test agent identity and memory integration."""

    def setUp(self):
        """Create an agent with mocked memory storage."""
        self.memory = Mock(spec=BaseMemory)
        self.agent = ExampleAgent("Example", "Testing", self.memory)

    def test_initializes_agent_identity(self):
        self.assertEqual(self.agent.name, "Example")
        self.assertEqual(self.agent.role, "Testing")

    def test_rejects_empty_agent_name(self):
        """Verify empty agent names are rejected."""
        with self.assertRaises(ValueError):
            ExampleAgent("", "Testing")

    def test_rejects_whitespace_agent_name(self):
        """Verify whitespace-only agent names are rejected."""
        with self.assertRaises(ValueError):
            ExampleAgent("   ", "Testing")

    def test_rejects_empty_agent_role(self):
        """Verify empty agent roles are rejected."""
        with self.assertRaises(ValueError):
            ExampleAgent("Example", "")

    def test_rejects_whitespace_agent_role(self):
        """Verify whitespace-only agent roles are rejected."""
        with self.assertRaises(ValueError):
            ExampleAgent("Example", "   ")

    def test_generates_uuid_v4_when_agent_id_is_not_provided(self):
        """Verify a UUID v4 is generated automatically."""
        self.assertIsInstance(uuid.UUID(self.agent.agent_id), uuid.UUID)
        self.assertEqual(uuid.UUID(self.agent.agent_id).version, 4)

    def test_accepts_valid_uuid_v4(self):
        """Verify an existing UUID v4 is preserved."""
        expected_id = str(uuid.uuid4())
        agent = ExampleAgent("Example", "Testing", agent_id=expected_id)

        self.assertEqual(agent.agent_id, expected_id)

    def test_rejects_invalid_uuid(self):
        """Verify malformed agent identifiers are rejected."""
        with self.assertRaises(ValueError):
            ExampleAgent("Example", "Testing", agent_id="invalid-uuid")

    def test_rejects_uuid_version_other_than_four(self):
        """Verify UUID versions other than four are rejected."""
        legacy_id = str(uuid.uuid1())

        with self.assertRaises(ValueError):
            ExampleAgent("Example", "Testing", agent_id=legacy_id)

    def test_agent_id_is_read_only(self):
        """Verify the public agent identifier cannot be reassigned."""
        with self.assertRaises(AttributeError):
            self.agent.agent_id = str(uuid.uuid4())

    def test_accepts_optional_organizational_metadata(self):
        """Verify optional organizational metadata is stored."""
        agent = ExampleAgent(
            "Example",
            "Testing",
            formal_name="Example Specialist",
            division_id="engineering_technology",
            manager_agent_id=str(uuid.uuid4()),
        )

        self.assertEqual(agent.formal_name, "Example Specialist")
        self.assertEqual(agent.division_id, "engineering_technology")
        self.assertIsNotNone(agent.manager_agent_id)

    def test_defaults_optional_metadata_to_none(self):
        """Verify organizational metadata defaults to None."""
        self.assertIsNone(self.agent.formal_name)
        self.assertIsNone(self.agent.division_id)
        self.assertIsNone(self.agent.manager_agent_id)


    def test_accepts_job_title(self):
        """Verify an organizational job title is stored."""
        agent = ExampleAgent(
            "Example",
            "Testing",
            job_title="Division Head",
        )

        self.assertEqual(agent.job_title, "Division Head")

    def test_defaults_job_title_to_none(self):
        """Verify job title defaults to None."""
        self.assertIsNone(self.agent.job_title)

    def test_normalizes_job_title(self):
        """Verify surrounding whitespace is removed from job titles."""
        agent = ExampleAgent(
            "Example",
            "Testing",
            job_title="  Senior Manager  ",
        )

        self.assertEqual(agent.job_title, "Senior Manager")

    def test_rejects_non_string_job_title(self):
        """Verify job titles must be strings or None."""
        with self.assertRaises(TypeError):
            ExampleAgent("Example", "Testing", job_title=123)

    def test_rejects_empty_job_title(self):
        """Verify empty job titles are rejected."""
        with self.assertRaises(ValueError):
            ExampleAgent("Example", "Testing", job_title="   ")

    def test_preserves_legacy_constructor_arguments(self):
        """Verify the legacy memory argument remains compatible."""
        self.assertIs(self.agent.memory, self.memory)

    def test_rejects_incomplete_agent(self):
        with self.assertRaises(TypeError):
            BaseAgent("Example", "Testing")

    def test_remembers_information(self):
        self.agent.remember("topic", "Agentic AI")
        self.memory.save.assert_called_once_with(
            "Example:topic",
            "Agentic AI",
        )

    def test_recalls_information(self):
        self.memory.retrieve.return_value = "Agentic AI"
        result = self.agent.recall("topic")

        self.assertEqual(result, "Agentic AI")
        self.memory.retrieve.assert_called_once_with("Example:topic")

    def test_rejects_memory_without_configuration(self):
        agent = ExampleAgent("Example", "Testing")

        with self.assertRaises(RuntimeError):
            agent.remember("topic", "Agentic AI")

        with self.assertRaises(RuntimeError):
            agent.recall("topic")


    def test_rejects_non_string_agent_name(self):
        """Verify agent names must be strings."""
        with self.assertRaises(ValueError):
            ExampleAgent(123, "Testing")

    def test_rejects_non_string_agent_role(self):
        """Verify agent roles must be strings."""
        with self.assertRaises(ValueError):
            ExampleAgent("Example", 123)

    def test_rejects_invalid_memory_dependency(self):
        """Verify memory dependencies must implement BaseMemory."""
        with self.assertRaises(TypeError):
            ExampleAgent("Example", "Testing", memory=object())

    def test_rejects_non_string_formal_name(self):
        """Verify formal names must be strings or None."""
        with self.assertRaises(TypeError):
            ExampleAgent("Example", "Testing", formal_name=123)

    def test_rejects_empty_formal_name(self):
        """Verify empty formal names are rejected."""
        with self.assertRaises(ValueError):
            ExampleAgent("Example", "Testing", formal_name="   ")

    def test_rejects_non_string_division_id(self):
        """Verify division identifiers must be strings or None."""
        with self.assertRaises(TypeError):
            ExampleAgent("Example", "Testing", division_id=123)

    def test_rejects_empty_division_id(self):
        """Verify empty division identifiers are rejected."""
        with self.assertRaises(ValueError):
            ExampleAgent("Example", "Testing", division_id="   ")

    def test_rejects_invalid_manager_agent_id(self):
        """Verify manager identifiers must contain valid UUID values."""
        with self.assertRaises(ValueError):
            ExampleAgent("Example", "Testing", manager_agent_id="invalid-uuid")

    def test_rejects_non_string_manager_agent_id(self):
        """Verify manager identifiers must be strings or None."""
        with self.assertRaises(TypeError):
            ExampleAgent("Example", "Testing", manager_agent_id=123)

    def test_normalizes_optional_metadata(self):
        """Verify optional metadata is stripped of surrounding whitespace."""
        agent = ExampleAgent(
            "Example",
            "Testing",
            formal_name=" Example Specialist ",
            division_id=" engineering_technology ",
        )

        self.assertEqual(agent.formal_name, "Example Specialist")
        self.assertEqual(agent.division_id, "engineering_technology")


    def test_model_configuration_defaults_to_none(self):
        """Verify model configuration defaults to None."""
        agent = ExampleAgent("Example", "Testing")

        self.assertIsNone(agent.model_configuration)

    def test_accepts_agent_model_configuration(self):
        """Verify a valid agent model configuration is stored."""
        configuration = AgentModelConfiguration(
            preferred_model_id="ollama_qwen",
            selection_strategy="preferred",
        )
        agent = ExampleAgent(
            "Example",
            "Testing",
            model_configuration=configuration,
        )

        self.assertIs(agent.model_configuration, configuration)

    def test_rejects_invalid_model_configuration(self):
        """Verify invalid model configuration types are rejected."""
        with self.assertRaisesRegex(TypeError, "AgentModelConfiguration"):
            ExampleAgent(
                "Example",
                "Testing",
                model_configuration=object(),
            )

    def test_model_configuration_is_read_only(self):
        """Verify the public model configuration property is read-only."""
        agent = ExampleAgent("Example", "Testing")

        with self.assertRaises(AttributeError):
            agent.model_configuration = AgentModelConfiguration()

    def test_updates_model_configuration_internally(self):
        """Verify internal management can update model configuration."""
        configuration = AgentModelConfiguration(
            preferred_model_id="ollama_qwen",
            selection_strategy="preferred",
        )

        self.agent._update_model_configuration(configuration)

        self.assertIs(self.agent.model_configuration, configuration)

    def test_resets_model_configuration_internally(self):
        """Verify internal management can reset model configuration."""
        configuration = AgentModelConfiguration(
            preferred_model_id="ollama_qwen",
            selection_strategy="preferred",
        )
        self.agent._update_model_configuration(configuration)

        self.agent._update_model_configuration(None)

        self.assertIsNone(self.agent.model_configuration)

    def test_rejects_invalid_internal_model_configuration(self):
        """Verify internal management rejects invalid configuration types."""
        with self.assertRaisesRegex(TypeError, "AgentModelConfiguration"):
            self.agent._update_model_configuration(object())


    def test_updates_organizational_metadata_internally(self):
        """Verify internal management updates organizational references."""
        manager_id = str(uuid.uuid4())

        self.agent._update_organization(
            "engineering_technology",
            manager_id,
        )

        self.assertEqual(
            self.agent.division_id,
            "engineering_technology",
        )
        self.assertEqual(self.agent.manager_agent_id, manager_id)

    def test_normalizes_organizational_metadata_internally(self):
        """Verify organizational references are normalized."""
        manager_id = str(uuid.uuid4())

        self.agent._update_organization(
            " engineering_technology ",
            f" {manager_id} ",
        )

        self.assertEqual(
            self.agent.division_id,
            "engineering_technology",
        )
        self.assertEqual(self.agent.manager_agent_id, manager_id)

    def test_clears_organizational_metadata_internally(self):
        """Verify internal management can clear organizational references."""
        self.agent._update_organization(
            "engineering_technology",
            str(uuid.uuid4()),
        )

        self.agent._update_organization(None, None)

        self.assertIsNone(self.agent.division_id)
        self.assertIsNone(self.agent.manager_agent_id)

    def test_rejects_invalid_internal_division_id(self):
        """Verify invalid Division IDs are rejected without partial updates."""
        original_manager_id = str(uuid.uuid4())
        self.agent._update_organization(
            "engineering_technology",
            original_manager_id,
        )

        with self.assertRaises(TypeError):
            self.agent._update_organization(123, None)

        self.assertEqual(
            self.agent.division_id,
            "engineering_technology",
        )
        self.assertEqual(
            self.agent.manager_agent_id,
            original_manager_id,
        )

    def test_rejects_empty_internal_division_id(self):
        """Verify empty Division IDs are rejected."""
        with self.assertRaises(ValueError):
            self.agent._update_organization(" ", None)

        self.assertIsNone(self.agent.division_id)
        self.assertIsNone(self.agent.manager_agent_id)

    def test_rejects_invalid_internal_manager_id_atomically(self):
        """Verify invalid manager IDs do not partially update metadata."""
        original_manager_id = str(uuid.uuid4())
        self.agent._update_organization(
            "engineering_technology",
            original_manager_id,
        )

        with self.assertRaises(ValueError):
            self.agent._update_organization(
                "content_development",
                "invalid-uuid",
            )

        self.assertEqual(
            self.agent.division_id,
            "engineering_technology",
        )
        self.assertEqual(
            self.agent.manager_agent_id,
            original_manager_id,
        )



if __name__ == "__main__":
    unittest.main()
