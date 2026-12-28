"""Tests for CrewAI configuration."""

import math

from apps.ai.common.crewai_config import CrewAiConfig


class TestCrewAiConfig:
    def test_default_values(self):
        config = CrewAiConfig()

        assert config.agent_max_iterations == 15
        assert config.channel_suggestion_max_iterations == 2
        assert config.classifier_max_iterations == 5
        assert config.semantic_cache_enabled is False
        assert math.isclose(config.semantic_cache_similarity_threshold, 0.95)
        assert config.semantic_cache_ttl_seconds == 86400
        assert config.verbose is False

    def test_custom_values(self):
        config = CrewAiConfig(
            semantic_cache_enabled=False,
            semantic_cache_similarity_threshold=0.8,
            semantic_cache_ttl_seconds=3600,
        )

        assert config.semantic_cache_enabled is False
        assert math.isclose(config.semantic_cache_similarity_threshold, 0.8)
        assert config.semantic_cache_ttl_seconds == 3600
