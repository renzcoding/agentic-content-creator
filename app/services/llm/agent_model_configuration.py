class AgentModelConfiguration:
    """Store validated model preferences and constraints for one agent."""

    VALID_SELECTION_STRATEGIES = ("auto", "preferred", "manual")

    def __init__(
        self,
        preferred_model_id: str | None = None,
        selection_strategy: str = "auto",
        required_capabilities: tuple[str, ...] | list[str] = (),
        max_output_tokens: int | None = None,
        fallback_enabled: bool = True,
    ) -> None:
        """Initialize and validate agent-specific model configuration."""

        if preferred_model_id is not None:
            preferred_model_id = self._validate_identifier(
                preferred_model_id,
                "Preferred model ID",
            )

        if not isinstance(selection_strategy, str):
            raise TypeError("Selection strategy must be a string.")

        selection_strategy = selection_strategy.strip().lower()

        if selection_strategy not in self.VALID_SELECTION_STRATEGIES:
            raise ValueError(
                "Selection strategy must be one of: "
                + ", ".join(self.VALID_SELECTION_STRATEGIES)
                + "."
            )

        if selection_strategy in ("preferred", "manual"):
            if preferred_model_id is None:
                raise ValueError(
                    "Preferred model ID is required for "
                    f"'{selection_strategy}' selection."
                )

        if not isinstance(required_capabilities, (tuple, list)):
            raise TypeError(
                "Required capabilities must be a tuple or list."
            )

        normalized_capabilities = tuple(
            self._validate_identifier(
                capability,
                "Required capability",
            ).lower()
            for capability in required_capabilities
        )

        if max_output_tokens is not None:
            if isinstance(max_output_tokens, bool) or not isinstance(
                max_output_tokens,
                int,
            ):
                raise TypeError(
                    "Maximum output tokens must be an integer or None."
                )

            if max_output_tokens <= 0:
                raise ValueError(
                    "Maximum output tokens must be greater than zero."
                )

        if not isinstance(fallback_enabled, bool):
            raise TypeError("Fallback enabled must be a boolean.")

        if selection_strategy == "manual" and fallback_enabled:
            raise ValueError(
                "Manual selection cannot enable model fallback."
            )

        self._preferred_model_id = preferred_model_id
        self._selection_strategy = selection_strategy
        self._required_capabilities = normalized_capabilities
        self._max_output_tokens = max_output_tokens
        self._fallback_enabled = fallback_enabled

    @staticmethod
    def _validate_identifier(value: str, field_name: str) -> str:
        """Validate and normalize a non-empty string identifier."""
        if not isinstance(value, str):
            raise TypeError(f"{field_name} must be a string.")

        normalized_value = value.strip()

        if not normalized_value:
            raise ValueError(f"{field_name} must not be empty.")

        return normalized_value

    @property
    def preferred_model_id(self) -> str | None:
        """Return the preferred model identifier."""
        return self._preferred_model_id

    @property
    def selection_strategy(self) -> str:
        """Return the model selection strategy."""
        return self._selection_strategy

    @property
    def required_capabilities(self) -> tuple[str, ...]:
        """Return the required model capabilities."""
        return self._required_capabilities

    @property
    def max_output_tokens(self) -> int | None:
        """Return the maximum output token limit."""
        return self._max_output_tokens

    @property
    def fallback_enabled(self) -> bool:
        """Return whether model fallback is enabled."""
        return self._fallback_enabled
