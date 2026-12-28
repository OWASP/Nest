"""CrewAI assistant configuration."""

from dataclasses import dataclass


@dataclass
class CrewAiConfig:
    """CrewAI assistant configuration."""

    # Iteration caps are set on agents; CrewAI ignores a max_iter passed to a Crew.
    agent_max_iterations: int = 15
    channel_suggestion_max_iterations: int = 2
    classifier_max_iterations: int = 5
    # Off until answers have been evaluated: a cached answer is served to every similar query.
    semantic_cache_enabled: bool = False
    semantic_cache_similarity_threshold: float = 0.95
    semantic_cache_ttl_seconds: int = 86400  # 24 hours
    # Verbose mode prints prompts, user messages and tool output to the container logs.
    verbose: bool = False


CREWAI_CONFIG = CrewAiConfig()
