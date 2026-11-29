import unittest

from app.services.llm.agent_model_configuration import (
    AgentModelConfiguration,
)


class TestAgentModelConfiguration(unittest.TestCase):
    """Test agent-specific model configuration."""

    def test_uses_valid_default_values(self):
        configuration = AgentModelConfiguration()

        self.assertIsNone(configuration.preferred_model_id)
        self.assertEqual(configuration.selection_strategy, "auto")
        self.assertEqual(configuration.required_capabilities, ())
        self.assertIsNone(configuration.max_output_tokens)
        self.assertTrue(configuration.fallback_enabled)

    def test_normalizes_configuration_values(self):
        configuration = AgentModelConfiguration(
            preferred_model_id=" local-qwen ",
            selection_strategy=" PREFERRED ",
            required_capabilities=[" TEXT-GENERATION ", " CHAT "],
            max_output_tokens=512,
        )

        self.assertEqual(configuration.preferred_model_id, "local-qwen")
        self.assertEqual(configuration.selection_strategy, "preferred")
        self.assertEqual(
            configuration.required_capabilities,
            ("text-generation", "chat"),
        )
        self.assertEqual(configuration.max_output_tokens, 512)

    def test_accepts_manual_selection_without_fallback(self):
        configuration = AgentModelConfiguration(
            preferred_model_id="local-qwen",
            selection_strategy="manual",
            fallback_enabled=False,
        )

        self.assertEqual(configuration.selection_strategy, "manual")
        self.assertFalse(configuration.fallback_enabled)

    def test_rejects_manual_selection_with_fallback(self):
        with self.assertRaisesRegex(ValueError, "cannot enable model fallback"):
            AgentModelConfiguration(
                preferred_model_id="local-qwen",
                selection_strategy="manual",
                fallback_enabled=True,
            )

    def test_rejects_missing_preferred_model_id(self):
        for strategy in ("preferred", "manual"):
            with self.subTest(strategy=strategy):
                with self.assertRaisesRegex(
                    ValueError,
                    "Preferred model ID is required",
                ):
                    AgentModelConfiguration(selection_strategy=strategy)

    def test_rejects_invalid_preferred_model_id(self):
        for value in ("", " ", 123):
            with self.subTest(value=value):
                with self.assertRaises((TypeError, ValueError)):
                    AgentModelConfiguration(preferred_model_id=value)

    def test_rejects_invalid_selection_strategy(self):
        with self.assertRaises(TypeError):
            AgentModelConfiguration(selection_strategy=None)

        with self.assertRaises(ValueError):
            AgentModelConfiguration(selection_strategy="unknown")

    def test_rejects_invalid_required_capabilities(self):
        with self.assertRaises(TypeError):
            AgentModelConfiguration(required_capabilities="chat")

        for capability in ("", " ", None):
            with self.subTest(capability=capability):
                with self.assertRaises((TypeError, ValueError)):
                    AgentModelConfiguration(
                        required_capabilities=(capability,)
                    )

    def test_rejects_invalid_max_output_tokens(self):
        for value in (0, -1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    AgentModelConfiguration(max_output_tokens=value)

        for value in (True, 512.0, "512"):
            with self.subTest(value=value):
                with self.assertRaises(TypeError):
                    AgentModelConfiguration(max_output_tokens=value)

    def test_rejects_non_boolean_fallback_enabled(self):
        with self.assertRaises(TypeError):
            AgentModelConfiguration(fallback_enabled=1)

    def test_normalizes_capabilities_to_immutable_tuple(self):
        capabilities = ["chat", "text-generation"]
        configuration = AgentModelConfiguration(
            required_capabilities=capabilities
        )

        capabilities.append("vision")

        self.assertEqual(
            configuration.required_capabilities,
            ("chat", "text-generation"),
        )
        self.assertIsInstance(
            configuration.required_capabilities,
            tuple,
        )


if __name__ == "__main__":
    unittest.main()
