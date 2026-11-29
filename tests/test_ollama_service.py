import json
import unittest
from io import BytesIO
from unittest.mock import patch
from urllib.error import URLError

from app.services.ollama_service import generate_response


class TestOllamaService(unittest.TestCase):
    """Test Ollama integration without requiring a running model."""

    def test_rejects_empty_prompt(self):
        """Ensure empty prompts are rejected."""
        with self.assertRaises(ValueError):
            generate_response(" ")

    # Mock the HTTP request to avoid requiring a running Ollama server.
    @patch("app.services.ollama_service.urlopen")
    def test_returns_generated_response(self, mock_urlopen):
        """Ensure generated text is extracted and trimmed."""
        # Simulate the JSON response returned by the Ollama API.
        response_data = json.dumps({
            "response": "  Ollama is working.  "
        }).encode("utf-8")
        mock_urlopen.return_value = BytesIO(response_data)

        result = generate_response("Test prompt")

        self.assertEqual(result, "Ollama is working.")
        mock_urlopen.assert_called_once()


    @patch("app.services.ollama_service.urlopen")
    def test_rejects_invalid_json_response(self, mock_urlopen):
        """Reject responses that cannot be decoded as JSON."""
        mock_urlopen.return_value = BytesIO(b"invalid json")

        with self.assertRaisesRegex(ValueError, "invalid JSON"):
            generate_response("Test prompt")

    @patch("app.services.ollama_service.urlopen")
    def test_rejects_non_object_json_response(self, mock_urlopen):
        """Reject JSON responses that are not objects."""
        mock_urlopen.return_value = BytesIO(b'["unexpected"]')

        with self.assertRaisesRegex(ValueError, "JSON object"):
            generate_response("Test prompt")

    @patch("app.services.ollama_service.urlopen")
    def test_rejects_missing_response_field(self, mock_urlopen):
        """Reject JSON responses without a response field."""
        mock_urlopen.return_value = BytesIO(b'{"model": "qwen2.5:0.5b"}')

        with self.assertRaisesRegex(ValueError, "non-empty text"):
            generate_response("Test prompt")

    @patch("app.services.ollama_service.urlopen")
    def test_rejects_non_string_response(self, mock_urlopen):
        """Reject generated responses that are not strings."""
        mock_urlopen.return_value = BytesIO(b'{"response": 123}')

        with self.assertRaisesRegex(ValueError, "non-empty text"):
            generate_response("Test prompt")

    @patch("app.services.ollama_service.urlopen")
    def test_rejects_empty_generated_response(self, mock_urlopen):
        """Reject generated responses containing only whitespace."""
        mock_urlopen.return_value = BytesIO(b'{"response": "   "}')

        with self.assertRaisesRegex(ValueError, "non-empty text"):
            generate_response("Test prompt")


    @patch("app.services.ollama_service.urlopen")
    def test_handles_connection_error(self, mock_urlopen):
        """Ensure connection errors become readable runtime errors."""
        # Simulate a network connection failure.
        mock_urlopen.side_effect = URLError("Connection failed")

        with self.assertRaisesRegex(RuntimeError, "Ollama request failed"):
            # Execute the service using the mocked HTTP response.
            generate_response("Test prompt")


    @patch("app.services.ollama_service.urlopen")
    def test_uses_custom_model_and_output_tokens(self, mock_urlopen):
        """Verify custom model settings are sent to the Ollama API."""
        from app.services.ollama_service import OLLAMA_URL

        mock_urlopen.return_value = BytesIO(
            b'{"response": "Generated response"}'
        )

        generate_response(
            "Test prompt",
            model_name="qwen2.5:7b",
            max_output_tokens=1024,
        )

        request = mock_urlopen.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))

        self.assertEqual(request.full_url, OLLAMA_URL)
        self.assertEqual(payload["model"], "qwen2.5:7b")
        self.assertEqual(payload["options"]["num_predict"], 1024)

    @patch("app.services.ollama_service.urlopen")
    def test_preserves_legacy_model_and_token_defaults(self, mock_urlopen):
        """Verify legacy defaults remain unchanged."""
        from app.services.ollama_service import (
            DEFAULT_MAX_OUTPUT_TOKENS,
            OLLAMA_MODEL,
        )

        mock_urlopen.return_value = BytesIO(
            b'{"response": "Generated response"}'
        )

        generate_response("Test prompt")

        request = mock_urlopen.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))

        self.assertEqual(payload["model"], OLLAMA_MODEL)
        self.assertEqual(
            payload["options"]["num_predict"],
            DEFAULT_MAX_OUTPUT_TOKENS,
        )

    def test_rejects_empty_model_name(self):
        """Reject explicitly provided empty model names."""
        with self.assertRaisesRegex(ValueError, "Model name"):
            generate_response("Test prompt", model_name=" ")

    def test_rejects_invalid_output_token_limit(self):
        """Reject invalid output token limits."""
        for value in (0, -1, True, "128"):
            with self.subTest(value=value):
                with self.assertRaises(
                    (TypeError, ValueError)
                ):
                    generate_response(
                        "Test prompt",
                        max_output_tokens=value,
                    )


if __name__ == "__main__":
    unittest.main()
