"""Tests for LLM configuration."""

import os
from unittest.mock import Mock, patch

import pytest

from apps.ai.common.llm_config import get_llm


class TestLLMConfig:
    """Test cases for LLM configuration."""

    @patch.dict(os.environ, {"LLM_PROVIDER": "openai"})
    @patch("apps.ai.common.llm_config.settings")
    @patch("apps.ai.common.llm_config.LLM")
    def test_get_llm_openai_default(self, mock_llm, mock_settings):
        """Test getting OpenAI LLM with default model."""
        mock_settings.OPEN_AI_SECRET_KEY = "test-key"  # noqa: S105
        mock_llm_instance = Mock()
        mock_llm.return_value = mock_llm_instance

        result = get_llm()

        mock_llm.assert_called_once_with(
            model="gpt-4.1-mini",
            api_key="test-key",
            temperature=0.1,
        )
        assert result == mock_llm_instance

    @patch.dict(
        os.environ,
        {"LLM_PROVIDER": "openai", "OPENAI_MODEL_NAME": "gpt-4"},
    )
    @patch("apps.ai.common.llm_config.settings")
    @patch("apps.ai.common.llm_config.LLM")
    def test_get_llm_openai_custom_model(self, mock_llm, mock_settings):
        """Test getting OpenAI LLM with custom model."""
        mock_settings.OPEN_AI_SECRET_KEY = "test-key"  # noqa: S105
        mock_llm_instance = Mock()
        mock_llm.return_value = mock_llm_instance

        result = get_llm()

        mock_llm.assert_called_once_with(
            model="gpt-4",
            api_key="test-key",
            temperature=0.1,
        )
        assert result == mock_llm_instance

    @patch.dict(os.environ, {"LLM_PROVIDER": "unsupported"})
    def test_get_llm_unsupported_provider(self):
        """Test getting LLM with unsupported provider raises ValueError."""
        with pytest.raises(ValueError, match="Unsupported LLM provider: unsupported"):
            get_llm()

    @patch.dict(os.environ, {"LLM_PROVIDER": "google"})
    @patch("apps.ai.common.llm_config.settings")
    @patch("apps.ai.common.llm_config.LLM")
    def test_get_llm_google(self, mock_llm, mock_settings):
        """Test getting Google LLM with default model."""
        mock_settings.GOOGLE_API_KEY = "test-google-key"
        mock_llm_instance = Mock()
        mock_llm.return_value = mock_llm_instance

        result = get_llm()

        mock_llm.assert_called_once_with(
            model="gemini/gemini-2.5-flash",
            api_key="test-google-key",
            temperature=0.1,
        )
        assert result == mock_llm_instance

    @patch.dict(
        os.environ,
        {"LLM_PROVIDER": "google", "GOOGLE_MODEL_NAME": "gemini-pro"},
    )
    @patch("apps.ai.common.llm_config.settings")
    @patch("apps.ai.common.llm_config.LLM")
    def test_get_llm_google_custom_model(self, mock_llm, mock_settings):
        """Test getting Google LLM with custom model."""
        mock_settings.GOOGLE_API_KEY = "test-google-key"
        mock_llm_instance = Mock()
        mock_llm.return_value = mock_llm_instance

        result = get_llm()

        mock_llm.assert_called_once_with(
            model="gemini/gemini-pro",
            api_key="test-google-key",
            temperature=0.1,
        )
        assert result == mock_llm_instance

    @patch.dict(
        os.environ,
        {
            "LLM_PROVIDER": "bedrock",
            "BEDROCK_MODEL_NAME": "approved-profile",
            "AWS_DEFAULT_REGION": "eu-west-1",
        },
        clear=True,
    )
    @patch("apps.ai.common.llm_config.LLM")
    def test_get_llm_bedrock(self, mock_llm):
        """Use the explicitly configured model and region without API keys."""
        assert get_llm() == mock_llm.return_value
        mock_llm.assert_called_once_with(
            model="bedrock/approved-profile",
            region_name="eu-west-1",
            temperature=0.1,
            max_tokens=1024,
            stream=False,
        )

    @pytest.mark.parametrize("missing", ["BEDROCK_MODEL_NAME", "AWS_DEFAULT_REGION"])
    @pytest.mark.parametrize("value", ["", "   ", None])
    @patch("apps.ai.common.llm_config.LLM")
    def test_get_llm_bedrock_requires_explicit_configuration(self, mock_llm, missing, value):
        """Do not silently choose a model or region for Bedrock."""
        env = {
            "LLM_PROVIDER": "bedrock",
            "BEDROCK_MODEL_NAME": "approved-profile",
            "AWS_DEFAULT_REGION": "eu-west-1",
        }
        if value is None:
            del env[missing]
        else:
            env[missing] = value
        with patch.dict(os.environ, env, clear=True), pytest.raises(ValueError, match="required"):
            get_llm()
        mock_llm.assert_not_called()
