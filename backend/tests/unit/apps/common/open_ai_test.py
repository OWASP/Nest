from unittest.mock import MagicMock, patch

import openai as openai_module
import pytest
from pydantic import BaseModel

from apps.common.open_ai import OpenAi


class ParseSchema(BaseModel):
    value: str


# Constants to replace magic values
DEFAULT_MAX_TOKENS = 1000
DEFAULT_MODEL = "gpt-4o-mini"
DEFAULT_TEMPERATURE = 0.7
DEFAULT_TIMEOUT = 30
DEFAULT_API_KEY = "test_secret_key"
DEFAULT_MAX_TOKENS_SET = 2000


class TestOpenAi:
    @pytest.fixture
    def openai_instance(self):
        return OpenAi()

    @patch("apps.common.open_ai.settings")
    @patch("openai.OpenAI")
    def test_init(self, mock_openai, mock_settings):
        mock_settings.OPEN_AI_SECRET_KEY = DEFAULT_API_KEY

        instance = OpenAi()

        mock_openai.assert_called_once_with(api_key=DEFAULT_API_KEY, timeout=DEFAULT_TIMEOUT)
        assert instance.max_tokens == DEFAULT_MAX_TOKENS
        assert instance.model == DEFAULT_MODEL
        assert instance.temperature == DEFAULT_TEMPERATURE

    def test_set_images(self, openai_instance):
        """Test set_images stores images and returns self for chaining."""
        images = ["data:image/png;base64,abc123"]
        result = openai_instance.set_images(images)

        assert result is openai_instance
        assert openai_instance.images == images

    @patch("apps.common.open_ai.settings")
    @patch("openai.OpenAI")
    def test_init_custom_timeout(self, mock_openai, mock_settings):
        mock_settings.OPEN_AI_SECRET_KEY = DEFAULT_API_KEY

        OpenAi(timeout=90)

        mock_openai.assert_called_once_with(api_key=DEFAULT_API_KEY, timeout=90)

    @pytest.mark.parametrize(
        ("input_content", "expected_input"), [("Test input content", "Test input content")]
    )
    def test_set_input(self, openai_instance, input_content, expected_input):
        result = openai_instance.set_input(input_content)
        assert result.input == expected_input

    @pytest.mark.parametrize(
        ("max_tokens", "expected_max_tokens"), [(DEFAULT_MAX_TOKENS_SET, DEFAULT_MAX_TOKENS_SET)]
    )
    def test_set_max_tokens(self, openai_instance, max_tokens, expected_max_tokens):
        result = openai_instance.set_max_tokens(max_tokens)
        assert result.max_tokens == expected_max_tokens

    @pytest.mark.parametrize(
        ("prompt_content", "expected_prompt"), [("Test prompt content", "Test prompt content")]
    )
    def test_set_prompt(self, openai_instance, prompt_content, expected_prompt):
        result = openai_instance.set_prompt(prompt_content)
        assert result.prompt == expected_prompt

    @patch("apps.common.open_ai.logger")
    @patch("openai.OpenAI")
    def test_complete_general_exception(self, mock_openai, mock_logger):
        """Test that general exceptions are caught and logged with type."""
        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = Exception("API error")
        mock_openai.return_value = mock_client
        openai_instance = OpenAi()
        openai_instance.set_prompt("Test prompt").set_input("Test input")
        response = openai_instance.complete()

        assert response is None

        mock_logger.exception.assert_called_once_with(
            "Unexpected OpenAI API error: %s",
            "Exception",
        )

    def test_user_content_text_only(self, openai_instance):
        """Test user_content returns text-only content when no images."""
        openai_instance.set_input("What is OWASP?")

        content = openai_instance.user_content

        assert isinstance(content, list)
        assert len(content) == 1
        assert content[0] == {"type": "text", "text": "What is OWASP?"}

    def test_user_content_with_images(self, openai_instance):
        """Test user_content returns multimodal content list with images."""
        openai_instance.set_input("What is in this image?")
        openai_instance.set_images(["data:image/png;base64,abc123"])

        content = openai_instance.user_content

        assert isinstance(content, list)
        assert len(content) == 2
        assert content[0] == {
            "text": "What is in this image?",
            "type": "text",
        }
        assert content[1] == {
            "image_url": {"url": "data:image/png;base64,abc123"},
            "type": "image_url",
        }

    def test_user_content_with_multiple_images(self, openai_instance):
        """Test user_content with multiple images."""
        openai_instance.set_input("Describe these images")
        openai_instance.set_images(
            [
                "data:image/png;base64,img1",
                "data:image/jpeg;base64,img2",
            ]
        )

        content = openai_instance.user_content

        assert isinstance(content, list)
        assert len(content) == 3
        assert content[0] == {
            "text": "Describe these images",
            "type": "text",
        }
        assert content[1]["type"] == "image_url"
        assert content[2]["type"] == "image_url"

    @patch("apps.common.open_ai.logger")
    @patch("openai.OpenAI")
    def test_complete_api_connection_error(self, mock_openai, mock_logger):
        """Test that APIConnectionError is caught and logged."""
        mock_client = MagicMock()
        mock_request = MagicMock()
        api_error = openai_module.APIConnectionError(request=mock_request)
        mock_client.chat.completions.create.side_effect = api_error
        mock_openai.return_value = mock_client
        openai_instance = OpenAi()
        openai_instance.set_prompt("Test prompt").set_input("Test input")
        response = openai_instance.complete()

        assert response is None

        mock_logger.exception.assert_called_once_with(
            "OpenAI connection failed. Check network connectivity and firewall/proxy settings."
        )

    @patch("openai.OpenAI")
    def test_complete_success(self, mock_openai):
        """Test successful completion returns the message content."""
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "Generated response content"
        mock_client.chat.completions.create.return_value = mock_response
        mock_openai.return_value = mock_client

        openai_instance = OpenAi()
        openai_instance.set_prompt("Test prompt").set_input("Test input")
        response = openai_instance.complete()

        assert response == "Generated response content"
        mock_client.chat.completions.create.assert_called_once()

    @patch("apps.common.open_ai.logger")
    @patch("openai.OpenAI")
    def test_complete_authentication_error(self, mock_openai, mock_logger):
        """Test that AuthenticationError is caught and logged with specific message."""
        mock_client = MagicMock()
        # constructors for OpenAI SDK errors require response/body kwargs
        mock_response = MagicMock()
        auth_error = openai_module.AuthenticationError(
            "Invalid API key",
            response=mock_response,
            body={},
        )
        mock_client.chat.completions.create.side_effect = auth_error
        mock_openai.return_value = mock_client
        openai_instance = OpenAi()
        openai_instance.set_prompt("Test prompt").set_input("Test input")
        response = openai_instance.complete()

        assert response is None
        mock_logger.exception.assert_called_once_with(
            "OpenAI authentication failed: invalid or missing API key. "
            "Verify DJANGO_OPEN_AI_SECRET_KEY is set and valid."
        )

    @patch("apps.common.open_ai.logger")
    @patch("openai.OpenAI")
    def test_complete_rate_limit_error(self, mock_openai, mock_logger):
        """Test that RateLimitError is caught and logged with specific message."""
        mock_client = MagicMock()
        mock_response = MagicMock()
        rate_limit_error = openai_module.RateLimitError(
            "Rate limit exceeded",
            response=mock_response,
            body={},
        )
        mock_client.chat.completions.create.side_effect = rate_limit_error
        mock_openai.return_value = mock_client
        openai_instance = OpenAi()
        openai_instance.set_prompt("Test prompt").set_input("Test input")
        response = openai_instance.complete()

        assert response is None
        mock_logger.warning.assert_called_once_with(
            "OpenAI rate limit exceeded: %s. Request may be retried with backoff.",
            rate_limit_error,
        )
        mock_logger.exception.assert_not_called()

    @patch("apps.common.open_ai.logger")
    @patch("openai.OpenAI")
    def test_complete_bad_request_error(self, mock_openai, mock_logger):
        """Test that BadRequestError is caught and logged with specific message."""
        mock_client = MagicMock()
        mock_response = MagicMock()
        bad_request_error = openai_module.BadRequestError(
            "Invalid request",
            response=mock_response,
            body={},
        )
        mock_client.chat.completions.create.side_effect = bad_request_error
        mock_openai.return_value = mock_client
        openai_instance = OpenAi()
        openai_instance.set_prompt("Test prompt").set_input("Test input")
        response = openai_instance.complete()

        assert response is None
        mock_logger.exception.assert_called_once_with(
            "OpenAI invalid request. Check model name, message format, and input size."
        )

    @patch("apps.common.open_ai.logger")
    @patch("openai.OpenAI")
    def test_complete_generic_exception_includes_type(self, mock_openai, mock_logger):
        """Test that generic exceptions are caught with error type in log message."""
        mock_client = MagicMock()
        mock_client.chat.completions.create.side_effect = ValueError("Custom error")
        mock_openai.return_value = mock_client
        openai_instance = OpenAi()
        openai_instance.set_prompt("Test prompt").set_input("Test input")
        response = openai_instance.complete()

        assert response is None
        mock_logger.exception.assert_called_once_with(
            "Unexpected OpenAI API error: %s",
            "ValueError",
        )

    @patch("openai.OpenAI")
    def test_parse_success(self, mock_openai):
        """Test successful parse returns the parsed schema instance."""
        mock_client = MagicMock()
        mock_response = MagicMock()
        parsed_value = ParseSchema(value="parsed")
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.parsed = parsed_value
        mock_client.beta.chat.completions.parse.return_value = mock_response
        mock_openai.return_value = mock_client

        openai_instance = OpenAi()
        openai_instance.set_prompt("Test prompt").set_input("Test input")
        response = openai_instance.parse(ParseSchema)

        assert response is parsed_value
        mock_client.beta.chat.completions.parse.assert_called_once()
        _, kwargs = mock_client.beta.chat.completions.parse.call_args
        assert kwargs["response_format"] is ParseSchema
        assert kwargs["model"] == DEFAULT_MODEL
        assert kwargs["max_tokens"] == DEFAULT_MAX_TOKENS
        assert kwargs["temperature"] == DEFAULT_TEMPERATURE

    @patch("apps.common.open_ai.logger")
    @patch("openai.OpenAI")
    def test_parse_authentication_error(self, mock_openai, mock_logger):
        """Test that AuthenticationError is caught and logged."""
        mock_client = MagicMock()
        auth_error = openai_module.AuthenticationError(
            "Invalid API key",
            response=MagicMock(),
            body={},
        )
        mock_client.beta.chat.completions.parse.side_effect = auth_error
        mock_openai.return_value = mock_client

        openai_instance = OpenAi()
        openai_instance.set_prompt("Test prompt").set_input("Test input")
        response = openai_instance.parse(ParseSchema)

        assert response is None
        mock_logger.exception.assert_called_once_with(
            "OpenAI authentication failed: invalid or missing API key. "
            "Verify DJANGO_OPEN_AI_SECRET_KEY is set and valid."
        )

    @patch("apps.common.open_ai.logger")
    @patch("openai.OpenAI")
    def test_parse_logs_refusal(self, mock_openai, mock_logger):
        """A model refusal with no parsed payload is logged before returning None."""
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.parsed = None
        mock_response.choices[0].message.refusal = "I can't help with that."
        mock_client.beta.chat.completions.parse.return_value = mock_response
        mock_openai.return_value = mock_client

        openai_instance = OpenAi()
        openai_instance.set_prompt("Test prompt").set_input("Test input")
        response = openai_instance.parse(ParseSchema)

        assert response is None
        mock_logger.warning.assert_called_once_with(
            "OpenAI refused structured parse: %s",
            "I can't help with that.",
        )

    @patch("apps.common.open_ai.logger")
    @patch("openai.OpenAI")
    def test_parse_empty_choices_returns_none(self, mock_openai, mock_logger):
        """An empty choices list is logged as an unexpected error and returns None."""
        mock_client = MagicMock()
        mock_response = MagicMock()
        mock_response.choices = []
        mock_client.beta.chat.completions.parse.return_value = mock_response
        mock_openai.return_value = mock_client

        openai_instance = OpenAi()
        openai_instance.set_prompt("Test prompt").set_input("Test input")
        response = openai_instance.parse(ParseSchema)

        assert response is None
        mock_logger.exception.assert_called_once_with(
            "Unexpected OpenAI API error: %s",
            "IndexError",
        )

    @patch("apps.common.open_ai.logger")
    @patch("openai.OpenAI")
    def test_parse_rate_limit_error(self, mock_openai, mock_logger):
        """Test that RateLimitError is caught and logged as a warning."""
        mock_client = MagicMock()
        rate_limit_error = openai_module.RateLimitError(
            "Rate limit exceeded",
            response=MagicMock(),
            body={},
        )
        mock_client.beta.chat.completions.parse.side_effect = rate_limit_error
        mock_openai.return_value = mock_client

        openai_instance = OpenAi()
        openai_instance.set_prompt("Test prompt").set_input("Test input")
        response = openai_instance.parse(ParseSchema)

        assert response is None
        mock_logger.warning.assert_called_once_with(
            "OpenAI rate limit exceeded: %s. Request may be retried with backoff.",
            rate_limit_error,
        )
        mock_logger.exception.assert_not_called()

    @patch("apps.common.open_ai.logger")
    @patch("openai.OpenAI")
    def test_parse_bad_request_error(self, mock_openai, mock_logger):
        """Test that BadRequestError is caught and logged."""
        mock_client = MagicMock()
        bad_request_error = openai_module.BadRequestError(
            "Invalid request",
            response=MagicMock(),
            body={},
        )
        mock_client.beta.chat.completions.parse.side_effect = bad_request_error
        mock_openai.return_value = mock_client

        openai_instance = OpenAi()
        openai_instance.set_prompt("Test prompt").set_input("Test input")
        response = openai_instance.parse(ParseSchema)

        assert response is None
        mock_logger.exception.assert_called_once_with(
            "OpenAI invalid request. Check model name, message format, and input size."
        )

    @patch("apps.common.open_ai.logger")
    @patch("openai.OpenAI")
    def test_parse_api_connection_error(self, mock_openai, mock_logger):
        """Test that APIConnectionError is caught and logged."""
        mock_client = MagicMock()
        api_error = openai_module.APIConnectionError(request=MagicMock())
        mock_client.beta.chat.completions.parse.side_effect = api_error
        mock_openai.return_value = mock_client

        openai_instance = OpenAi()
        openai_instance.set_prompt("Test prompt").set_input("Test input")
        response = openai_instance.parse(ParseSchema)

        assert response is None
        mock_logger.exception.assert_called_once_with(
            "OpenAI connection failed. Check network connectivity and firewall/proxy settings."
        )

    @patch("apps.common.open_ai.logger")
    @patch("openai.OpenAI")
    def test_parse_generic_exception_includes_type(self, mock_openai, mock_logger):
        """Test that generic exceptions are caught with error type in log message."""
        mock_client = MagicMock()
        mock_client.beta.chat.completions.parse.side_effect = ValueError("Custom error")
        mock_openai.return_value = mock_client

        openai_instance = OpenAi()
        openai_instance.set_prompt("Test prompt").set_input("Test input")
        response = openai_instance.parse(ParseSchema)

        assert response is None
        mock_logger.exception.assert_called_once_with(
            "Unexpected OpenAI API error: %s",
            "ValueError",
        )
