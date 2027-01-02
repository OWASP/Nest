"""Tests for the channel suggestion flow."""

from unittest.mock import patch

import pytest

from apps.ai.flows.channel_suggestions import NO_MATCH, suggest_channels

SUGGESTED_CHANNELS = [{"description": "Contributing.", "id": "C111", "name": "contribute"}]


@pytest.fixture
def mocks():
    with (
        patch("apps.ai.flows.channel_suggestions.create_channel_agent") as create_channel_agent,
        patch("apps.ai.flows.channel_suggestions.execute_task") as execute_task,
        patch(
            "apps.ai.flows.channel_suggestions.get_suggested_channels",
            return_value=SUGGESTED_CHANNELS,
        ) as get_suggested_channels,
        patch("apps.ai.flows.channel_suggestions.Conversation") as conversation,
    ):
        synced = conversation.objects.filter.return_value.exclude.return_value
        synced.values_list.return_value = []
        yield {
            "conversation": conversation,
            "create_channel_agent": create_channel_agent,
            "execute_task": execute_task,
            "get_suggested_channels": get_suggested_channels,
            "synced": synced,
        }


@pytest.mark.parametrize("text", ["", "   ", None])
def test_empty_message_is_skipped(mocks, text):
    assert suggest_channels(text, channel_id="C001") is None
    mocks["execute_task"].assert_not_called()


def test_returns_suggestions_with_known_channels(mocks):
    response = "Welcome! Try <#C111> to start contributing."
    mocks["execute_task"].return_value = f"  {response}\n"

    assert (
        suggest_channels(
            "Hi, I want to contribute to OWASP.",
            channel_id="C001",
            channel_name="introductions",
            channel_purpose="Say hello.",
        )
        == response
    )

    mocks["create_channel_agent"].assert_called_once_with("C001")
    mocks["get_suggested_channels"].assert_called_once_with("C001")
    kwargs = mocks["execute_task"].call_args.kwargs
    assert "Hi, I want to contribute to OWASP." in kwargs["task_description"]
    assert "#introductions channel (<#C001>)" in kwargs["task_description"]
    assert "Channel purpose: Say hello." in kwargs["task_description"]
    assert NO_MATCH in kwargs["expected_output"]


def test_describes_channel_without_name_or_purpose(mocks):
    mocks["execute_task"].return_value = NO_MATCH

    suggest_channels("Hello", channel_id="C001")

    description = mocks["execute_task"].call_args.kwargs["task_description"]
    assert "#C001 channel" in description
    assert "Channel purpose: not set" in description


def test_accepts_entity_channels_synced_from_slack(mocks):
    response = "The Juice Shop team is in <#C999|project-juiceshop>."
    mocks["execute_task"].return_value = response
    mocks["synced"].values_list.return_value = ["C999"]

    assert suggest_channels("I use Juice Shop for training.", channel_id="C001") == response
    mocks["conversation"].objects.filter.assert_called_once_with(slack_channel_id__in={"C999"})
    mocks["conversation"].objects.filter.return_value.exclude.assert_called_once_with(
        slack_channel_id="C001"
    )


@pytest.mark.parametrize(
    "response",
    [
        NO_MATCH,
        f"{NO_MATCH} but maybe <#C111>",
        "Welcome to OWASP!",
        "Join #contribute to get started.",
    ],
)
def test_returns_none_without_a_match(mocks, response):
    mocks["execute_task"].return_value = response

    assert suggest_channels("Hello everyone, I am Alex.", channel_id="C001") is None


@pytest.mark.parametrize("response", ["Try <#C111> and <#C000>.", "You could ask in <#C001>."])
def test_returns_none_for_unknown_or_current_channel(mocks, response):
    mocks["execute_task"].return_value = response

    assert suggest_channels("I want to contribute.", channel_id="C001") is None
