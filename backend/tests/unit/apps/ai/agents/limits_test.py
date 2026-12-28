"""Check that every agent carries an iteration cap and stays quiet."""

from importlib import import_module
from unittest.mock import patch

import pytest

from apps.ai.common.crewai_config import CREWAI_CONFIG


@pytest.mark.parametrize(
    ("module_name", "factory_name", "max_iterations"),
    [
        ("apps.ai.agents.channel.agent", "create_channel_agent", 2),
        ("apps.ai.agents.chapter.agent", "create_chapter_agent", 15),
        ("apps.ai.agents.clarification.agent", "create_clarification_agent", 15),
        ("apps.ai.agents.community.agent", "create_community_agent", 15),
        ("apps.ai.agents.contribution.agent", "create_contribution_agent", 15),
        ("apps.ai.agents.project.agent", "create_project_agent", 15),
        ("apps.ai.agents.rag.agent", "create_rag_agent", 15),
        ("apps.ai.agents.synthesizer.agent", "create_synthesizer_agent", 15),
        ("apps.ai.query_analyzer", "create_query_analyzer_agent", 5),
        ("apps.ai.router", "create_router_agent", 5),
    ],
)
def test_agent_iteration_cap_and_verbosity(module_name, factory_name, max_iterations):
    module = import_module(module_name)

    with patch.object(module, "Agent") as mock_agent, patch.object(module, "get_llm"):
        getattr(module, factory_name)()

    kwargs = mock_agent.call_args.kwargs
    assert kwargs["max_iter"] == max_iterations
    assert kwargs["verbose"] is False


def test_crews_are_not_verbose_by_default():
    assert CREWAI_CONFIG.verbose is False
