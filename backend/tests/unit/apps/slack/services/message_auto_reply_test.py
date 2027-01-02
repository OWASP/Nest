"""Tests for message auto reply service."""

from unittest.mock import Mock, patch

import pytest
from slack_sdk.errors import SlackApiError, SlackRequestError

from apps.slack.apps import SlackConfig
from apps.slack.models import Conversation, Message, Workspace
from apps.slack.services.message_auto_reply import (
    _is_unanswered,
    generate_ai_reply_if_unanswered,
    suggest_channels_for_message,
)

TEST_BOT_TOKEN = "xoxb-test-token"  # noqa: S105


class TestMessageAutoReply:
    """Test cases for message auto reply functionality."""

    @pytest.fixture
    def mock_workspace(self):
        """Mock workspace object."""
        workspace = Mock(spec=Workspace)
        workspace.slack_workspace_id = "T123456"
        workspace.bot_token = TEST_BOT_TOKEN
        return workspace

    @pytest.fixture
    def mock_conversation(self, mock_workspace):
        """Mock conversation object."""
        conversation = Mock(spec=Conversation)
        conversation.slack_channel_id = "C123456"
        conversation.workspace = mock_workspace
        conversation.is_nest_bot_assistant_enabled = True
        return conversation

    @pytest.fixture
    def mock_message(self, mock_conversation):
        """Mock message object."""
        message = Mock(spec=Message)
        message.id = 1
        message.slack_message_id = "1234567890.123456"
        message.text = "What is OWASP?"
        message.conversation = mock_conversation
        return message

    @patch.object(SlackConfig, "app")
    @patch("apps.slack.services.message_auto_reply.Message.objects.get")
    @patch("apps.slack.services.message_auto_reply.process_ai_query")
    @patch("apps.slack.services.message_auto_reply.get_response_blocks")
    def test_generate_ai_reply_success(
        self,
        mock_get_response_blocks,
        mock_process_ai_query,
        mock_message_get,
        mock_app,
        mock_message,
    ):
        """Test successful AI reply generation."""
        mock_message_get.return_value = mock_message
        mock_process_ai_query.return_value = "OWASP is a security organization..."
        mock_get_response_blocks.return_value = [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "OWASP is a security organization...",
                },
            }
        ]
        mock_client = Mock()
        mock_app.client = mock_client
        mock_client.conversations_history.return_value = {
            "messages": [{"ts": "1234567890.123456", "reply_count": 0}]
        }

        generate_ai_reply_if_unanswered(mock_message.id)

        assert mock_client.conversations_history.call_count == 2
        mock_client.conversations_history.assert_called_with(
            channel=mock_message.conversation.slack_channel_id,
            oldest=mock_message.slack_message_id,
            latest=mock_message.slack_message_id,
            inclusive=True,
            limit=1,
        )
        mock_process_ai_query.assert_called_once_with(
            query=mock_message.text, channel_id=mock_message.conversation.slack_channel_id
        )
        mock_get_response_blocks.assert_called_once_with("OWASP is a security organization...")
        mock_client.chat_postMessage.assert_called_once_with(
            channel=mock_message.conversation.slack_channel_id,
            blocks=[
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": "OWASP is a security organization...",
                    },
                }
            ],
            text="OWASP is a security organization...",
            mrkdwn=False,
            parse="none",
            thread_ts=mock_message.slack_message_id,
        )

    @patch("apps.slack.services.message_auto_reply.Message.objects.get")
    def test_generate_ai_reply_message_not_found(self, mock_message_get):
        """Test handling when message doesn't exist."""
        mock_message_get.side_effect = Message.DoesNotExist()

        generate_ai_reply_if_unanswered(99999)

    @patch.object(SlackConfig, "app", None)
    @patch("apps.slack.services.message_auto_reply.Message.objects.get")
    @patch("apps.slack.services.message_auto_reply.logger")
    def test_generate_ai_reply_slack_app_not_configured(
        self, mock_logger, mock_message_get, mock_message
    ):
        """Test when Slack app is not configured."""
        mock_message_get.return_value = mock_message

        generate_ai_reply_if_unanswered(mock_message.id)

        mock_logger.warning.assert_called_once_with("Slack app is not configured")

    @patch("apps.slack.services.message_auto_reply.Message.objects.get")
    @patch("apps.slack.services.message_auto_reply.process_ai_query")
    def test_generate_ai_reply_assistant_disabled(
        self, mock_process_ai_query, mock_message_get, mock_message
    ):
        """Test when assistant is disabled for conversation."""
        mock_message.conversation.is_nest_bot_assistant_enabled = False
        mock_message_get.return_value = mock_message

        generate_ai_reply_if_unanswered(mock_message.id)

        mock_process_ai_query.assert_not_called()

    @patch.object(SlackConfig, "app")
    @patch("apps.slack.services.message_auto_reply.Message.objects.get")
    @patch("apps.slack.services.message_auto_reply.process_ai_query")
    def test_generate_ai_reply_has_thread_replies(
        self, mock_process_ai_query, mock_message_get, mock_app, mock_message
    ):
        """Test when message already has replies."""
        mock_message_get.return_value = mock_message
        mock_client = Mock()
        mock_app.client = mock_client
        mock_client.conversations_history.return_value = {
            "messages": [{"ts": "1234567890.123456", "reply_count": 2}]
        }

        generate_ai_reply_if_unanswered(mock_message.id)

        mock_process_ai_query.assert_not_called()

    @pytest.mark.parametrize("response", [{}, {"messages": []}])
    @patch.object(SlackConfig, "app")
    @patch("apps.slack.services.message_auto_reply.Message.objects.get")
    @patch("apps.slack.services.message_auto_reply.process_ai_query")
    def test_generate_ai_reply_unknown_thread(
        self, mock_process_ai_query, mock_message_get, mock_app, mock_message, response
    ):
        """Do not answer when Slack has not returned the parent message."""
        mock_message_get.return_value = mock_message
        mock_app.client.conversations_history.return_value = response

        generate_ai_reply_if_unanswered(mock_message.id)

        mock_process_ai_query.assert_not_called()
        mock_app.client.chat_postMessage.assert_not_called()
        mock_app.client.reactions_add.assert_not_called()

    @patch.object(SlackConfig, "app")
    @patch("apps.slack.services.message_auto_reply.Message.objects.get")
    @patch("apps.slack.services.message_auto_reply.process_ai_query")
    @patch("apps.slack.services.message_auto_reply.get_response_blocks")
    @patch("apps.slack.services.message_auto_reply.logger")
    def test_generate_ai_reply_slack_api_error(
        self,
        mock_logger,
        mock_get_response_blocks,
        mock_process_ai_query,
        mock_message_get,
        mock_app,
        mock_message,
    ):
        """Test when Slack API error occurs while checking replies."""
        mock_message_get.return_value = mock_message
        mock_client = Mock()
        mock_app.client = mock_client
        mock_client.conversations_history.side_effect = SlackApiError("API Error", response=Mock())
        mock_process_ai_query.return_value = "OWASP is a security organization..."
        mock_get_response_blocks.return_value = [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "OWASP is a security organization...",
                },
            }
        ]

        generate_ai_reply_if_unanswered(mock_message.id)

        mock_logger.exception.assert_called_once_with("Error checking for replies for message")
        mock_process_ai_query.assert_not_called()
        mock_client.chat_postMessage.assert_not_called()
        mock_client.reactions_add.assert_not_called()

    @patch.object(SlackConfig, "app")
    @patch("apps.slack.services.message_auto_reply.Message.objects.get")
    @patch("apps.slack.services.message_auto_reply.process_ai_query")
    def test_generate_ai_reply_no_ai_response(
        self,
        mock_process_ai_query,
        mock_message_get,
        mock_app,
        mock_message,
    ):
        """Test when AI doesn't return a response."""
        mock_message_get.return_value = mock_message
        mock_client = Mock()
        mock_app.client = mock_client
        mock_client.conversations_history.return_value = {
            "messages": [{"ts": "1234567890.123456", "reply_count": 0}]
        }
        mock_process_ai_query.return_value = None

        generate_ai_reply_if_unanswered(mock_message.id)

        mock_client.chat_postMessage.assert_not_called()

    @patch.object(SlackConfig, "app")
    @patch("apps.slack.services.message_auto_reply.Message.objects.get")
    @patch("apps.slack.services.message_auto_reply.process_ai_query")
    def test_generate_ai_reply_empty_response(
        self,
        mock_process_ai_query,
        mock_message_get,
        mock_app,
        mock_message,
    ):
        """Test when AI returns empty response."""
        mock_message_get.return_value = mock_message
        mock_client = Mock()
        mock_app.client = mock_client
        mock_client.conversations_history.return_value = {
            "messages": [{"ts": "1234567890.123456", "reply_count": 0}]
        }
        mock_process_ai_query.return_value = ""

        generate_ai_reply_if_unanswered(mock_message.id)

        mock_client.chat_postMessage.assert_not_called()

    @pytest.mark.parametrize(
        "response",
        [
            {"messages": [{"ts": "other", "reply_count": 0}]},
            {"messages": [{"ts": "1234567890.123456", "reply_count": 1}]},
        ],
    )
    def test_reply_confirmation_requires_exact_unanswered_parent(self, mock_message, response):
        """Reject a different parent or a parent that already has replies."""
        client = Mock()
        client.conversations_history.return_value = response
        assert _is_unanswered(client, mock_message) is False

    def test_reply_arriving_during_generation_prevents_send(self, mocker, mock_message):
        """Skip a generated response when another reply arrives first."""
        mocker.patch(
            "apps.slack.services.message_auto_reply.Message.objects.get", return_value=mock_message
        )
        process = mocker.patch(
            "apps.slack.services.message_auto_reply.process_ai_query", return_value="answer"
        )
        app = mocker.patch.object(SlackConfig, "app")
        app.client.conversations_history.side_effect = [
            {"messages": [{"ts": mock_message.slack_message_id}]},
            {"messages": [{"ts": mock_message.slack_message_id, "reply_count": 1}]},
        ]
        generate_ai_reply_if_unanswered(mock_message.id)
        process.assert_called_once()
        app.client.chat_postMessage.assert_not_called()


def test_confirmation_network_failure_is_closed():
    """Reject automatic replies when Slack confirmation cannot be fetched."""
    client = Mock()
    client.conversations_history.side_effect = SlackRequestError("connection failed")
    message = Mock(slack_message_id="123.000")
    assert _is_unanswered(client, message) is False


def test_auto_reply_escapes_fallback_special_characters(mocker):
    """Keep special characters literal in a delayed reply's fallback text."""
    message = Mock(id=1, text="question", slack_message_id="123.000")
    message.conversation.is_nest_bot_assistant_enabled = True
    mocker.patch(
        "apps.slack.services.message_auto_reply.Message.objects.get", return_value=message
    )
    mocker.patch(
        "apps.slack.services.message_auto_reply.process_ai_query", return_value="A & B < C > D"
    )
    blocks = [{"type": "section"}]
    mocker.patch("apps.slack.services.message_auto_reply.get_response_blocks", return_value=blocks)
    app = mocker.patch.object(SlackConfig, "app")
    app.client.conversations_history.return_value = {"messages": [{"ts": "123.000"}]}
    generate_ai_reply_if_unanswered(1)
    app.client.chat_postMessage.assert_called_once_with(
        channel=message.conversation.slack_channel_id,
        blocks=blocks,
        text="A &amp; B &lt; C &gt; D",
        mrkdwn=False,
        parse="none",
        thread_ts="123.000",
    )


class TestSuggestChannelsForMessage:
    """Test cases for channel suggestions in monitored channels."""

    @pytest.fixture
    def message(self, mocker, settings):
        settings.NESTBOT_AI_ASSISTANT_ENABLED = True
        message = Mock(id=1, text="Hi, I want to contribute.", slack_message_id="123.000")
        message.conversation.is_nest_bot_channel_suggestions_enabled = True
        message.conversation.name = "introductions"
        message.conversation.nest_bot_description = ""
        message.conversation.purpose = "Say hello."
        message.conversation.slack_channel_id = "C111"
        mocker.patch(
            "apps.slack.services.message_auto_reply.Message.objects.get", return_value=message
        )
        return message

    @pytest.fixture
    def process_channel_suggestions(self, mocker):
        return mocker.patch(
            "apps.slack.services.message_auto_reply.process_channel_suggestions",
            return_value="Try <#C222> & say hi",
        )

    def test_posts_suggestions_in_thread(self, mocker, message, process_channel_suggestions):
        blocks = [{"type": "section"}]
        mocker.patch(
            "apps.slack.services.message_auto_reply.get_response_blocks", return_value=blocks
        )
        app = mocker.patch.object(SlackConfig, "app")

        suggest_channels_for_message(1)

        process_channel_suggestions.assert_called_once_with(
            "Hi, I want to contribute.",
            channel_id="C111",
            channel_name="introductions",
            channel_purpose="Say hello.",
        )
        app.client.chat_postMessage.assert_called_once_with(
            channel="C111",
            blocks=blocks,
            text="Try &lt;#C222&gt; &amp; say hi",
            mrkdwn=False,
            parse="none",
            thread_ts="123.000",
        )

    def test_prefers_nest_bot_description_over_slack_purpose(
        self, mocker, message, process_channel_suggestions
    ):
        message.conversation.nest_bot_description = "People introduce themselves here."
        mocker.patch.object(SlackConfig, "app")

        suggest_channels_for_message(1)

        assert (
            process_channel_suggestions.call_args.kwargs["channel_purpose"]
            == "People introduce themselves here."
        )

    def test_stays_silent_without_a_match(self, mocker, message, process_channel_suggestions):
        process_channel_suggestions.return_value = None
        app = mocker.patch.object(SlackConfig, "app")

        suggest_channels_for_message(1)

        app.client.chat_postMessage.assert_not_called()
        app.client.reactions_add.assert_not_called()

    def test_skips_when_suggestions_are_disabled_for_channel(
        self, mocker, message, process_channel_suggestions
    ):
        message.conversation.is_nest_bot_channel_suggestions_enabled = False
        mocker.patch.object(SlackConfig, "app")

        suggest_channels_for_message(1)

        process_channel_suggestions.assert_not_called()

    def test_skips_missing_message(self, mocker, message, process_channel_suggestions):
        mocker.patch(
            "apps.slack.services.message_auto_reply.Message.objects.get",
            side_effect=Message.DoesNotExist,
        )
        mocker.patch.object(SlackConfig, "app")

        suggest_channels_for_message(1)

        process_channel_suggestions.assert_not_called()

    def test_skips_when_slack_app_is_not_configured(
        self, mocker, message, process_channel_suggestions
    ):
        mocker.patch.object(SlackConfig, "app", None)

        suggest_channels_for_message(1)

        process_channel_suggestions.assert_not_called()

    def test_skips_when_assistant_is_disabled(
        self, mocker, message, process_channel_suggestions, settings
    ):
        settings.NESTBOT_AI_ASSISTANT_ENABLED = False
        mocker.patch.object(SlackConfig, "app")

        suggest_channels_for_message(1)

        process_channel_suggestions.assert_not_called()
