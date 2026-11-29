import unittest
from unittest.mock import Mock

from app.services.llm.base_provider import BaseLLMProvider
from app.services.llm.model_configuration import ModelConfiguration
from app.services.llm.model_budget_manager import (
    BudgetExceededError,
    ModelBudgetManager,
)
from app.services.llm.model_health_checker import ModelHealthChecker
from app.services.llm.model_registry import ModelRegistry
from app.services.llm.model_router import ModelRouter
from app.services.llm.model_selection_policy import ModelSelectionPolicy
from app.services.llm.model_usage_tracker import ModelUsageTracker
from app.services.llm.agent_model_configuration import (
    AgentModelConfiguration,
)

class FakeProvider(BaseLLMProvider):
    """Provide deterministic text generation for router tests."""

    def __init__(self, response="Generated response"):
        """Initialize the fake provider with a configured response."""
        self.response = response
        self.received_prompts = []

    def generate(self, prompt: str) -> str:
        """Record the prompt and return the configured response."""
        self.received_prompts.append(prompt)
        return self.response


class TestModelRouter(unittest.TestCase):
    """Test model routing, provider delegation, and usage tracking."""

    def setUp(self):
        """Initialize reusable routing dependencies."""
        self.registry = ModelRegistry()
        self.local_model = ModelConfiguration(
            model_id="local-qwen",
            provider_id="ollama",
            model_name="qwen2.5:0.5b",
            is_local=True,
            capabilities=("text-generation",),
            input_cost_per_1k_tokens=1.0,
            output_cost_per_1k_tokens=1.0,
        )
        self.registry.register(self.local_model)

        self.provider = FakeProvider()
        self.health_check = Mock(return_value=True)
        self.health_checker = ModelHealthChecker(self.health_check)
        self.selection_policy = ModelSelectionPolicy(self.registry)
        self.usage_tracker = ModelUsageTracker()

        self.router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": self.provider},
        )

    def test_implements_base_provider_contract(self):
        """Ensure the router implements the existing provider contract."""
        self.assertIsInstance(self.router, BaseLLMProvider)

    def test_generates_response_using_local_provider(self):
        """Verify successful generation through the selected provider."""
        response = self.router.generate("Create a project plan")

        self.assertEqual(response, "Generated response")
        self.assertEqual(
            self.provider.received_prompts,
            ["Create a project plan"],
        )
        self.assertEqual(
            self.router.last_selected_model_id,
            "local-qwen",
        )

    def test_clears_last_selected_model_after_failed_generation(self):
        """Ensure failed requests do not retain stale selection metadata."""
        self.router.generate("First successful request")
        self.assertEqual(
            self.router.last_selected_model_id,
            "local-qwen",
        )

        self.health_check.return_value = False

        with self.assertRaisesRegex(RuntimeError, "unhealthy"):
            self.router.generate("Second failed request")

        self.assertIsNone(self.router.last_selected_model_id)

    def test_records_usage_after_successful_generation(self):
        """Verify estimated token usage is recorded after generation."""
        self.router.generate("Create a project plan")

        usage = self.usage_tracker.get_usage("local-qwen")

        self.assertEqual(usage["request_count"], 1)
        self.assertGreater(usage["input_tokens"], 0)
        self.assertGreater(usage["output_tokens"], 0)

    def test_does_not_record_usage_when_generation_fails(self):
        """Ensure failed generation does not create usage records."""
        self.provider.response = ""

        with self.assertRaises(RuntimeError):
            self.router.generate("Create a project plan")

        usage = self.usage_tracker.get_usage("local-qwen")

        self.assertEqual(usage["request_count"], 0)

    def test_rejects_unhealthy_model(self):
        """Ensure unhealthy models are rejected before generation."""
        self.health_check.return_value = False

        with self.assertRaisesRegex(RuntimeError, "unhealthy"):
            self.router.generate("Create a project plan")

        self.assertEqual(self.provider.received_prompts, [])

    def test_rejects_unregistered_provider(self):
        """Ensure routing fails when no provider adapter is registered."""
        provider_model = ModelConfiguration(
            model_id="missing-provider-model",
            provider_id="missing",
            model_name="missing-model",
            is_local=True,
        )
        self.registry.register(provider_model)

        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": self.provider},
            preferred_model_id="missing-provider-model",
        )

        with self.assertRaisesRegex(RuntimeError, "No provider registered"):
            router.generate("Create a project plan")

    def test_rejects_unapproved_cloud_model(self):
        """Ensure cloud models require explicit approval."""
        cloud_model = ModelConfiguration(
            model_id="cloud-model",
            provider_id="cloud",
            model_name="cloud-model-v1",
            is_local=False,
            requires_approval=True,
        )
        self.registry.register(cloud_model)

        with self.assertRaisesRegex(ValueError, "No eligible model"):
            self.selection_policy.select_model(
                preferred_model_id="cloud-model",
            )

    def test_allows_explicitly_approved_cloud_model(self):
        """Ensure explicitly approved cloud models can be selected."""
        cloud_model = ModelConfiguration(
            model_id="cloud-model",
            provider_id="cloud",
            model_name="cloud-model-v1",
            is_local=False,
            requires_approval=True,
        )
        self.registry.register(cloud_model)

        selected = self.selection_policy.select_model(
            preferred_model_id="cloud-model",
            approved_model_ids=("cloud-model",),
        )

        self.assertEqual(selected.model_id, "cloud-model")

    def test_supports_manual_model_selection(self):
        """Verify the preferred model is selected explicitly."""
        second_model = ModelConfiguration(
            model_id="local-second",
            provider_id="ollama",
            model_name="second-model",
            is_local=True,
        )
        self.registry.register(second_model)

        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": self.provider},
            preferred_model_id="local-second",
        )

        router.generate("Use the preferred model")

        self.assertEqual(
            router.last_selected_model_id,
            "local-second",
        )

    def test_rejects_non_string_prompt(self):
        """Ensure prompts must be strings."""
        with self.assertRaises(TypeError):
            self.router.generate(None)

    def test_rejects_empty_prompt(self):
        """Ensure empty prompts are rejected."""
        with self.assertRaises(ValueError):
            self.router.generate("   ")

    def test_rejects_invalid_provider_mapping(self):
        """Ensure provider mappings contain valid provider instances."""
        with self.assertRaises(TypeError):
            ModelRouter(
                registry=self.registry,
                selection_policy=self.selection_policy,
                health_checker=self.health_checker,
                usage_tracker=self.usage_tracker,
                providers={"ollama": object()},
            )

    def test_rejects_mismatched_model_registries(self):
        """Ensure router and selection policy share the same registry."""
        another_registry = ModelRegistry()
        another_policy = ModelSelectionPolicy(another_registry)

        with self.assertRaisesRegex(
            ValueError,
            "Selection policy must use the router's model registry",
        ):
            ModelRouter(
                registry=self.registry,
                selection_policy=another_policy,
                health_checker=self.health_checker,
                usage_tracker=self.usage_tracker,
                providers={"ollama": self.provider},
            )

    def test_rejects_missing_dependencies(self):
        """Ensure required dependencies are validated."""
        with self.assertRaises(TypeError):
            ModelRouter(
                registry=None,
                selection_policy=self.selection_policy,
                health_checker=self.health_checker,
                usage_tracker=self.usage_tracker,
                providers={"ollama": self.provider},
            )


    def test_falls_back_when_first_model_is_unhealthy(self):
        """Verify unhealthy candidates are skipped during fallback."""
        backup_model = ModelConfiguration(
            model_id="local-backup",
            provider_id="ollama",
            model_name="backup-model",
            is_local=True,
            capabilities=("text-generation",),
        )
        self.registry.register(backup_model)
        self.health_check.side_effect = [False, True]

        response = self.router.generate("Test fallback")

        self.assertEqual(response, "Generated response")
        self.assertEqual(
            self.router.last_selected_model_id,
            "local-backup",
        )
        self.assertEqual(self.provider.received_prompts, ["Test fallback"])

    def test_falls_back_when_provider_generation_raises(self):
        """Verify provider errors trigger the next eligible model."""
        class FailingProvider(BaseLLMProvider):
            """Simulate a provider that cannot generate a response."""

            def generate(self, prompt: str) -> str:
                """Raise an error to simulate provider failure."""
                raise RuntimeError("Provider unavailable")

        backup_model = ModelConfiguration(
            model_id="local-backup",
            provider_id="backup",
            model_name="backup-model",
            is_local=True,
            capabilities=("text-generation",),
        )
        self.registry.register(backup_model)

        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={
                "ollama": FailingProvider(),
                "backup": self.provider,
            },
        )

        response = router.generate("Test provider fallback")

        self.assertEqual(response, "Generated response")
        self.assertEqual(
            router.last_selected_model_id,
            "local-backup",
        )
        self.assertEqual(
            self.provider.received_prompts,
            ["Test provider fallback"],
        )


    def test_retries_provider_within_configured_limit(self):
        """Verify generation retries stop after a successful attempt."""
        class SequenceProvider(BaseLLMProvider):
            """Return configured responses in sequence."""

            def __init__(self):
                """Initialize the response sequence and attempt counter."""
                self.attempts = 0

            def generate(self, prompt: str) -> str:
                """Simulate two failures followed by a successful response."""
                self.attempts += 1

                if self.attempts < 3:
                    raise RuntimeError("Temporary provider failure")

                return "Recovered response"

        provider = SequenceProvider()
        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": provider},
            max_retries=2,
        )

        response = router.generate("Retry test")

        self.assertEqual(response, "Recovered response")
        self.assertEqual(provider.attempts, 3)
        self.assertEqual(router.last_selected_model_id, "local-qwen")

    def test_stops_after_configured_retry_limit(self):
        """Verify failed generation does not exceed the retry limit."""
        class AlwaysFailingProvider(BaseLLMProvider):
            """Simulate a provider that always fails."""

            def __init__(self):
                """Initialize the attempt counter."""
                self.attempts = 0

            def generate(self, prompt: str) -> str:
                """Raise an error and count each generation attempt."""
                self.attempts += 1
                raise RuntimeError("Provider unavailable")

        provider = AlwaysFailingProvider()
        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": provider},
            max_retries=2,
        )

        with self.assertRaisesRegex(RuntimeError, "Provider unavailable"):
            router.generate("Retry limit test")

        self.assertEqual(provider.attempts, 3)
        self.assertEqual(
            self.usage_tracker.get_usage("local-qwen")["request_count"],
            0,
        )


    def test_manual_selection_does_not_fallback_to_another_model(self):
        """Verify manual selection never silently switches models."""
        backup_model = ModelConfiguration(
            model_id="local-backup",
            provider_id="backup",
            model_name="backup-model",
            is_local=True,
            capabilities=("text-generation",),
        )
        self.registry.register(backup_model)

        class FailingProvider(BaseLLMProvider):
            """Simulate failure of the manually selected provider."""

            def generate(self, prompt: str) -> str:
                """Raise an error instead of generating a response."""
                raise RuntimeError("Manual model unavailable")

        backup_provider = FakeProvider()

        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={
                "ollama": FailingProvider(),
                "backup": backup_provider,
            },
            preferred_model_id="local-qwen",
        )

        with self.assertRaisesRegex(RuntimeError, "Manual model unavailable"):
            router.generate("Manual selection test")

        self.assertEqual(backup_provider.received_prompts, [])
        self.assertIsNone(router.last_selected_model_id)


    def test_rejects_negative_max_retries(self):
        """Ensure negative retry limits are rejected."""
        with self.assertRaisesRegex(ValueError, "must not be negative"):
            ModelRouter(
                registry=self.registry,
                selection_policy=self.selection_policy,
                health_checker=self.health_checker,
                usage_tracker=self.usage_tracker,
                providers={"ollama": self.provider},
                max_retries=-1,
            )

    def test_rejects_non_integer_max_retries(self):
        """Ensure non-integer retry limits are rejected."""
        for invalid_value in ("2", 1.5, None):
            with self.subTest(value=invalid_value):
                with self.assertRaises(TypeError):
                    ModelRouter(
                        registry=self.registry,
                        selection_policy=self.selection_policy,
                        health_checker=self.health_checker,
                        usage_tracker=self.usage_tracker,
                        providers={"ollama": self.provider},
                        max_retries=invalid_value,
                    )

    def test_rejects_boolean_max_retries(self):
        """Ensure boolean values are not accepted as retry limits."""
        for invalid_value in (True, False):
            with self.subTest(value=invalid_value):
                with self.assertRaises(TypeError):
                    ModelRouter(
                        registry=self.registry,
                        selection_policy=self.selection_policy,
                        health_checker=self.health_checker,
                        usage_tracker=self.usage_tracker,
                        providers={"ollama": self.provider},
                        max_retries=invalid_value,
                    )


    def test_does_not_retry_generation_when_usage_tracking_fails(self):
        """Ensure usage tracking failures do not repeat successful generation."""
        self.usage_tracker.record_usage = Mock(
            side_effect=RuntimeError("Usage tracking unavailable")
        )

        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": self.provider},
            max_retries=2,
        )

        with self.assertRaisesRegex(
            RuntimeError,
            "Usage tracking unavailable",
        ):
            router.generate("Create a project plan")

        self.assertEqual(
            self.provider.received_prompts,
            ["Create a project plan"],
        )


    def test_budget_exceeded_prevents_provider_generation(self):
        """Ensure requests exceeding budget never reach the provider."""
        budget_manager = ModelBudgetManager(
            usage_tracker=self.usage_tracker,
            budget_limits={"local-qwen": 0.0},
        )
        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": self.provider},
            budget_manager=budget_manager,
        )

        with self.assertRaises(BudgetExceededError):
            router.generate("Create a project plan")

        self.assertEqual(self.provider.received_prompts, [])
        self.assertEqual(
            self.usage_tracker.get_usage("local-qwen")["request_count"],
            0,
        )

    def test_auto_routing_falls_back_when_model_budget_is_exceeded(self):
        """Ensure automatic routing skips over-budget candidates."""
        backup_model = ModelConfiguration(
            model_id="local-backup",
            provider_id="ollama",
            model_name="backup-model",
            is_local=True,
            capabilities=("text-generation",),
        )
        self.registry.register(backup_model)

        budget_manager = ModelBudgetManager(
            usage_tracker=self.usage_tracker,
            budget_limits={"local-qwen": 0.0},
        )
        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": self.provider},
            budget_manager=budget_manager,
        )

        response = router.generate("Use automatic model routing")

        self.assertEqual(response, "Generated response")
        self.assertEqual(router.last_selected_model_id, "local-backup")
        self.assertEqual(
            self.provider.received_prompts,
            ["Use automatic model routing"],
        )

    def test_manual_selection_does_not_fallback_on_budget_exceeded(self):
        """Ensure manual model selection never silently changes models."""
        backup_model = ModelConfiguration(
            model_id="local-backup",
            provider_id="ollama",
            model_name="backup-model",
            is_local=True,
            capabilities=("text-generation",),
        )
        self.registry.register(backup_model)

        budget_manager = ModelBudgetManager(
            usage_tracker=self.usage_tracker,
            budget_limits={"local-qwen": 0.0},
        )
        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": self.provider},
            preferred_model_id="local-qwen",
            budget_manager=budget_manager,
        )

        with self.assertRaises(BudgetExceededError):
            router.generate("Use the manually selected model")

        self.assertEqual(self.provider.received_prompts, [])

    def test_rejects_budget_manager_with_different_usage_tracker(self):
        """Ensure budget and routing calculations share usage history."""
        another_tracker = ModelUsageTracker()
        budget_manager = ModelBudgetManager(
            usage_tracker=another_tracker,
            budget_limits={"local-qwen": 1.0},
        )

        with self.assertRaisesRegex(
            ValueError,
            "Budget manager must use the router's usage tracker",
        ):
            ModelRouter(
                registry=self.registry,
                selection_policy=self.selection_policy,
                health_checker=self.health_checker,
                usage_tracker=self.usage_tracker,
                providers={"ollama": self.provider},
                budget_manager=budget_manager,
            )



    def test_generates_with_agent_model_configuration(self):
        """Verify agent settings reach the selected model-aware provider."""

        class ModelAwareProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.received_model_settings = []

            def generate_with_model(
                self,
                prompt,
                model_name,
                max_output_tokens=None,
            ):
                self.received_prompts.append(prompt)
                self.received_model_settings.append(
                    (model_name, max_output_tokens)
                )
                return self.response

        provider = ModelAwareProvider()

        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": provider},
        )

        agent_configuration = AgentModelConfiguration(
            preferred_model_id="local-qwen",
            selection_strategy="preferred",
            max_output_tokens=256,
            fallback_enabled=False,
        )

        response = router.generate_with_configuration(
            "Generate for this agent",
            agent_configuration,
        )

        self.assertEqual(response, "Generated response")
        self.assertEqual(
            provider.received_model_settings,
            [("qwen2.5:0.5b", 256)],
        )
        self.assertEqual(
            router.last_selected_model_id,
            "local-qwen",
        )


    def test_preferred_selection_falls_back_when_model_is_ineligible(self):
        """Fallback to an eligible model when the preferred model lacks capabilities."""

        class ModelAwareProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.received_models = []

            def generate_with_model(
                self,
                prompt,
                model_name,
                max_output_tokens=None,
            ):
                self.received_models.append(model_name)
                return self.response

        ineligible_model = ModelConfiguration(
            model_id="vision-model",
            provider_id="ollama",
            model_name="vision-model",
            is_local=True,
            capabilities=("vision",),
        )
        self.registry.register(ineligible_model)

        provider = ModelAwareProvider()
        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": provider},
        )

        configuration = AgentModelConfiguration(
            preferred_model_id="vision-model",
            selection_strategy="preferred",
            required_capabilities=("text-generation",),
            fallback_enabled=True,
        )

        response = router.generate_with_configuration(
            "Generate content",
            configuration,
        )

        self.assertEqual(response, "Generated response")
        self.assertEqual(
            provider.received_models,
            ["qwen2.5:0.5b"],
        )
        self.assertEqual(
            router.last_selected_model_id,
            "local-qwen",
        )

    def test_preferred_selection_rejects_ineligible_model_without_fallback(self):
        """Reject an ineligible preferred model when fallback is disabled."""

        ineligible_model = ModelConfiguration(
            model_id="vision-model",
            provider_id="ollama",
            model_name="vision-model",
            is_local=True,
            capabilities=("vision",),
        )
        self.registry.register(ineligible_model)

        configuration = AgentModelConfiguration(
            preferred_model_id="vision-model",
            selection_strategy="preferred",
            required_capabilities=("text-generation",),
            fallback_enabled=False,
        )

        with self.assertRaisesRegex(ValueError, "is not eligible"):
            self.router.generate_with_configuration(
                "Generate content",
                configuration,
            )

        self.assertEqual(self.provider.received_prompts, [])
        self.assertIsNone(self.router.last_selected_model_id)

    def test_preferred_selection_falls_back_when_generation_fails(self):
        """Verify preferred model failures use the next eligible model."""

        class ModelAwareProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.received_models = []

            def generate_with_model(
                self,
                prompt,
                model_name,
                max_output_tokens=None,
            ):
                self.received_models.append(model_name)

                if model_name == "preferred-model":
                    raise RuntimeError("Preferred model failed.")

                return self.response

        preferred_model = ModelConfiguration(
            model_id="local-preferred",
            provider_id="ollama",
            model_name="preferred-model",
            is_local=True,
            capabilities=("text-generation",),
        )
        self.registry.register(preferred_model)

        provider = ModelAwareProvider()

        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": provider},
        )

        configuration = AgentModelConfiguration(
            preferred_model_id="local-preferred",
            selection_strategy="preferred",
            fallback_enabled=True,
        )

        response = router.generate_with_configuration(
            "Generate content",
            configuration,
        )

        self.assertEqual(response, "Generated response")
        self.assertEqual(
            provider.received_models,
            ["preferred-model", "qwen2.5:0.5b"],
        )
        self.assertEqual(
            router.last_selected_model_id,
            "local-qwen",
        )

    def test_preferred_selection_does_not_fallback_when_disabled(self):
        """Ensure disabled fallback prevents switching from preferred model."""

        class ModelAwareProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.received_models = []

            def generate_with_model(
                self,
                prompt,
                model_name,
                max_output_tokens=None,
            ):
                self.received_models.append(model_name)
                raise RuntimeError("Model generation failed.")

        preferred_model = ModelConfiguration(
            model_id="local-preferred",
            provider_id="ollama",
            model_name="preferred-model",
            is_local=True,
            capabilities=("text-generation",),
        )
        self.registry.register(preferred_model)

        provider = ModelAwareProvider()

        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": provider},
        )

        configuration = AgentModelConfiguration(
            preferred_model_id="local-preferred",
            selection_strategy="preferred",
            fallback_enabled=False,
        )

        with self.assertRaisesRegex(RuntimeError, "Model generation failed"):
            router.generate_with_configuration(
                "Generate content",
                configuration,
            )

        self.assertEqual(
            provider.received_models,
            ["preferred-model"],
        )
        self.assertIsNone(router.last_selected_model_id)


    def test_auto_strategy_ignores_preferred_model_id(self):
        """Ensure auto strategy preserves local-first model selection."""

        class ModelAwareProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.received_models = []

            def generate_with_model(
                self,
                prompt,
                model_name,
                max_output_tokens=None,
            ):
                self.received_models.append(model_name)
                return self.response

        preferred_model = ModelConfiguration(
            model_id="local-preferred",
            provider_id="ollama",
            model_name="preferred-model",
            is_local=True,
            capabilities=("text-generation",),
        )
        self.registry.register(preferred_model)

        provider = ModelAwareProvider()

        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": provider},
        )

        configuration = AgentModelConfiguration(
            preferred_model_id="local-preferred",
            selection_strategy="auto",
        )

        response = router.generate_with_configuration(
            "Generate content",
            configuration,
        )

        self.assertEqual(response, "Generated response")
        self.assertEqual(
            provider.received_models,
            ["qwen2.5:0.5b"],
        )
        self.assertEqual(
            router.last_selected_model_id,
            "local-qwen",
        )


    def test_agent_manual_selection_uses_only_requested_model(self):
        """Ensure manual agent selection never switches models."""

        class ModelAwareProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.received_models = []

            def generate_with_model(
                self,
                prompt,
                model_name,
                max_output_tokens=None,
            ):
                self.received_models.append(model_name)
                return self.response

        preferred_model = ModelConfiguration(
            model_id="manual-model",
            provider_id="ollama",
            model_name="manual-model-v1",
            is_local=True,
            capabilities=("text-generation",),
        )
        self.registry.register(preferred_model)

        provider = ModelAwareProvider()

        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": provider},
        )

        configuration = AgentModelConfiguration(
            preferred_model_id="manual-model",
            selection_strategy="manual",
            fallback_enabled=False,
        )

        response = router.generate_with_configuration(
            "Generate content",
            configuration,
        )

        self.assertEqual(response, "Generated response")
        self.assertEqual(
            provider.received_models,
            ["manual-model-v1"],
        )
        self.assertEqual(
            router.last_selected_model_id,
            "manual-model",
        )

    def test_agent_manual_selection_rejects_unapproved_cloud_model(self):
        """Ensure agent configuration cannot bypass cloud approval."""

        cloud_model = ModelConfiguration(
            model_id="cloud-model",
            provider_id="ollama",
            model_name="cloud-model-v1",
            is_local=False,
            requires_approval=True,
            capabilities=("text-generation",),
        )
        self.registry.register(cloud_model)

        configuration = AgentModelConfiguration(
            preferred_model_id="cloud-model",
            selection_strategy="manual",
            fallback_enabled=False,
        )

        with self.assertRaisesRegex(ValueError, "No eligible model"):
            self.router.generate_with_configuration(
                "Generate content",
                configuration,
            )

        self.assertEqual(self.provider.received_prompts, [])
        self.assertIsNone(self.router.last_selected_model_id)


    def test_agent_configuration_rejects_legacy_provider_without_model_support(self):
        """Ensure explicit model selection requires model-aware providers."""

        configuration = AgentModelConfiguration(
            preferred_model_id="local-qwen",
            selection_strategy="preferred",
            fallback_enabled=False,
        )

        with self.assertRaisesRegex(TypeError, "model-aware"):
            self.router.generate_with_configuration(
                "Generate content",
                configuration,
            )

        self.assertEqual(
            self.provider.received_prompts,
            [],
        )
        self.assertIsNone(self.router.last_selected_model_id)


    def test_agent_configuration_does_not_mutate_global_router_settings(self):
        """Ensure agent requests do not mutate shared router configuration."""

        class ModelAwareProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.received_models = []

            def generate_with_model(
                self,
                prompt,
                model_name,
                max_output_tokens=None,
            ):
                self.received_models.append(
                    (model_name, max_output_tokens)
                )
                return self.response

        provider = ModelAwareProvider()

        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": provider},
            max_output_tokens=512,
        )

        original_settings = (
            router._preferred_model_id,
            router._approved_model_ids,
            router._required_capabilities,
            router._max_output_tokens,
        )

        configuration = AgentModelConfiguration(
            preferred_model_id="local-qwen",
            selection_strategy="preferred",
            max_output_tokens=256,
            fallback_enabled=False,
        )

        router.generate_with_configuration(
            "First agent request",
            configuration,
        )

        router.generate("Legacy request")

        self.assertEqual(
            provider.received_models,
            [
                ("qwen2.5:0.5b", 256),
            ],
        )
        self.assertEqual(
            provider.received_prompts,
            ["Legacy request"],
        )
        self.assertEqual(
            (
                router._preferred_model_id,
                router._approved_model_ids,
                router._required_capabilities,
                router._max_output_tokens,
            ),
            original_settings,
        )


    def test_agent_output_token_limit_is_used_for_budget_check(self):
        """Ensure agent output limits are enforced by the budget manager."""

        class ModelAwareProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.received_token_limits = []

            def generate_with_model(
                self,
                prompt,
                model_name,
                max_output_tokens=None,
            ):
                self.received_token_limits.append(max_output_tokens)
                return self.response

        provider = ModelAwareProvider()

        budget_manager = ModelBudgetManager(
            usage_tracker=self.usage_tracker,
            budget_limits={"local-qwen": 1.0},
        )

        original_check_request = budget_manager.check_request
        budget_manager.check_request = Mock(
            wraps=original_check_request
        )

        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": provider},
            budget_manager=budget_manager,
            max_output_tokens=512,
        )

        configuration = AgentModelConfiguration(
            preferred_model_id="local-qwen",
            selection_strategy="preferred",
            max_output_tokens=256,
            fallback_enabled=False,
        )

        prompt = "Generate content"

        response = router.generate_with_configuration(
            prompt,
            configuration,
        )

        self.assertEqual(response, "Generated response")
        budget_manager.check_request.assert_called_once_with(
            configuration=self.local_model,
            prompt=prompt,
            max_output_tokens=256,
        )
        self.assertEqual(
            provider.received_token_limits,
            [256],
        )

    def test_default_agent_token_limit_preserves_router_budget(self):
        """Use the router budget while leaving provider token limit unspecified."""

        class ModelAwareProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.received_token_limits = []

            def generate_with_model(
                self,
                prompt,
                model_name,
                max_output_tokens=None,
            ):
                self.received_token_limits.append(max_output_tokens)
                return self.response

        provider = ModelAwareProvider()
        budget_manager = ModelBudgetManager(
            usage_tracker=self.usage_tracker,
            budget_limits={"local-qwen": 1.0},
        )

        original_check_request = budget_manager.check_request
        budget_manager.check_request = Mock(
            wraps=original_check_request
        )

        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": provider},
            budget_manager=budget_manager,
            max_output_tokens=512,
        )

        configuration = AgentModelConfiguration(
            preferred_model_id="local-qwen",
            selection_strategy="preferred",
            fallback_enabled=False,
        )

        response = router.generate_with_configuration(
            "Generate content",
            configuration,
        )

        self.assertEqual(response, "Generated response")
        budget_manager.check_request.assert_called_once_with(
            configuration=self.local_model,
            prompt="Generate content",
            max_output_tokens=512,
        )
        self.assertEqual(
            provider.received_token_limits,
            [None],
        )

    def test_agent_configuration_cannot_bypass_exceeded_budget(self):
        """Ensure agent requests respect model budget restrictions."""

        class ModelAwareProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.generation_calls = 0

            def generate_with_model(
                self,
                prompt,
                model_name,
                max_output_tokens=None,
            ):
                self.generation_calls += 1
                return self.response

        provider = ModelAwareProvider()

        budget_manager = ModelBudgetManager(
            usage_tracker=self.usage_tracker,
            budget_limits={"local-qwen": 0.0},
        )

        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": provider},
            budget_manager=budget_manager,
        )

        configuration = AgentModelConfiguration(
            preferred_model_id="local-qwen",
            selection_strategy="manual",
            fallback_enabled=False,
        )

        with self.assertRaises(BudgetExceededError):
            router.generate_with_configuration(
                "Generate content",
                configuration,
            )

        self.assertEqual(provider.generation_calls, 0)
        self.assertIsNone(router.last_selected_model_id)
        self.assertEqual(
            self.usage_tracker.get_usage("local-qwen")["request_count"],
            0,
        )


    def test_agent_required_capabilities_filter_model_selection(self):
        """Ensure agent capabilities filter eligible models."""

        class ModelAwareProvider(FakeProvider):
            def __init__(self):
                super().__init__()
                self.received_models = []

            def generate_with_model(
                self,
                prompt,
                model_name,
                max_output_tokens=None,
            ):
                self.received_models.append(model_name)
                return self.response

        image_model = ModelConfiguration(
            model_id="local-image",
            provider_id="ollama",
            model_name="image-model",
            is_local=True,
            capabilities=("text-generation", "image-generation"),
        )
        self.registry.register(image_model)

        provider = ModelAwareProvider()

        router = ModelRouter(
            registry=self.registry,
            selection_policy=self.selection_policy,
            health_checker=self.health_checker,
            usage_tracker=self.usage_tracker,
            providers={"ollama": provider},
            required_capabilities=("text-generation",),
        )

        configuration = AgentModelConfiguration(
            selection_strategy="auto",
            required_capabilities=("image-generation",),
        )

        response = router.generate_with_configuration(
            "Generate an image prompt",
            configuration,
        )

        self.assertEqual(response, "Generated response")
        self.assertEqual(
            provider.received_models,
            ["image-model"],
        )
        self.assertEqual(
            router.last_selected_model_id,
            "local-image",
        )
        self.assertEqual(
            router._required_capabilities,
            ("text-generation",),
        )

if __name__ == "__main__":
    unittest.main()
