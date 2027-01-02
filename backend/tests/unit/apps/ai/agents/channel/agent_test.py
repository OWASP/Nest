"""Tests for the channel suggestion agent."""

from unittest.mock import patch

from apps.ai.agents.channel import agent as agent_module
from apps.ai.agents.community.tools import get_entity_channels
from apps.ai.common.crewai_config import CREWAI_CONFIG


def test_channel_agent_lists_suggested_channels_in_backstory():
    channels = [
        {"description": "Getting started as a contributor.", "id": "C111", "name": "contribute"}
    ]

    with (
        patch.object(agent_module, "Agent") as mock_agent,
        patch.object(agent_module, "get_llm"),
        patch.object(
            agent_module, "get_suggested_channels", return_value=channels
        ) as mock_get_suggested_channels,
    ):
        agent_module.create_channel_agent("C001")

    mock_get_suggested_channels.assert_called_once_with("C001")
    kwargs = mock_agent.call_args.kwargs
    assert "- <#C111> (contribute): Getting started as a contributor." in kwargs["backstory"]
    assert kwargs["max_iter"] == CREWAI_CONFIG.agent_max_iterations
    assert kwargs["tools"] == [get_entity_channels]
    assert kwargs["verbose"] is False
