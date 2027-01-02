"""Tests for the channels NestBot can suggest."""

from unittest.mock import Mock, patch

from apps.ai.agents.channel.channels import get_suggested_channels


def test_get_suggested_channels_returns_described_public_channels_of_the_workspace():
    conversation = Mock(
        nest_bot_description=" Getting started as a contributor.\n",
        slack_channel_id="C111",
    )
    conversation.name = "contribute"

    with patch("apps.ai.agents.channel.channels.Conversation") as mock_conversation:
        queryset = mock_conversation.objects.filter.return_value
        described = queryset.exclude.return_value
        described.exclude.return_value.order_by.return_value = [conversation]

        channels = get_suggested_channels("C001")

    assert channels == [
        {"description": "Getting started as a contributor.", "id": "C111", "name": "contribute"}
    ]
    mock_conversation.objects.filter.assert_called_once_with(
        is_archived=False,
        is_private=False,
        workspace__channels__slack_channel_id="C001",
    )
    queryset.exclude.assert_called_once_with(nest_bot_description="")
    described.exclude.assert_called_once_with(slack_channel_id="C001")
    described.exclude.return_value.order_by.assert_called_once_with("name")
