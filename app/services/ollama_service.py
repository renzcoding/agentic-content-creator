import json
from urllib.error import URLError
from urllib.request import Request, urlopen

from config.settings import OLLAMA_MODEL


# Define the local Ollama API endpoint.
OLLAMA_URL = "http://localhost:11434/api/generate"
DEFAULT_MAX_OUTPUT_TOKENS = 160


def generate_response(
    prompt: str,
    model_name: str | None = None,
    max_output_tokens: int | None = None,
) -> str:
    """Send a prompt to Ollama and validate the generated response."""

    # Validate the prompt before making an HTTP request.
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Prompt must be a non-empty string.")

    # Preserve legacy defaults when optional settings are omitted.
    if model_name is None:
        model_name = OLLAMA_MODEL
    elif not isinstance(model_name, str):
        raise TypeError("Model name must be a string.")
    else:
        model_name = model_name.strip()
        if not model_name:
            raise ValueError("Model name must not be empty.")

    if max_output_tokens is None:
        max_output_tokens = DEFAULT_MAX_OUTPUT_TOKENS
    elif isinstance(max_output_tokens, bool) or not isinstance(
        max_output_tokens, int
    ):
        raise TypeError("Maximum output tokens must be an integer.")
    elif max_output_tokens <= 0:
        raise ValueError("Maximum output tokens must be greater than zero.")

    # Prepare the request payload for Ollama.
    payload = json.dumps({
        "model": model_name,
        "prompt": prompt,
        "stream": False,
        "options": {"num_predict": max_output_tokens},
    }).encode("utf-8")

    # Build an HTTP POST request with JSON content.
    request = Request(
        OLLAMA_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        # Send the request and wait for the model response.
        with urlopen(request, timeout=120) as response:
            raw_response = response.read().decode("utf-8")

    # Convert network and response decoding errors into application errors.
    except (URLError, TimeoutError, UnicodeDecodeError) as error:
        raise RuntimeError(f"Ollama request failed: {error}") from error

    try:
        # Decode the API response as JSON.
        result = json.loads(raw_response)
    except json.JSONDecodeError as error:
        raise ValueError("Ollama returned invalid JSON.") from error

    # Ensure the API response has the expected structure.
    if not isinstance(result, dict):
        raise ValueError("Ollama response must be a JSON object.")

    generated_text = result.get("response")

    # Reject missing, non-string, or empty generated text.
    if not isinstance(generated_text, str) or not generated_text.strip():
        raise ValueError("Ollama response must contain non-empty text.")

    return generated_text.strip()
