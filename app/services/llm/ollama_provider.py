from app.services.llm.base_provider import BaseLLMProvider
from app.services.ollama_service import generate_response


class OllamaProvider(BaseLLMProvider):
    """Provide local LLM generation through Ollama."""

    def generate(self, prompt: str) -> str:
        """Generate text using the configured local Ollama model."""
        return generate_response(prompt)

    def generate_with_model(
        self,
        prompt: str,
        model_name: str,
        max_output_tokens: int | None = None,
    ) -> str:
        """Generate text using an explicitly selected Ollama model."""
        return generate_response(
            prompt,
            model_name=model_name,
            max_output_tokens=max_output_tokens,
        )
