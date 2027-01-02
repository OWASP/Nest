"""Tests for AI handler functionality."""

from unittest.mock import patch

import pytest

from apps.slack.commands.ai import Ai
from apps.slack.common.handlers.ai import (
    SLACK_SECTION_TEXT_LIMIT,
    get_blocks,
    get_default_response,
    get_error_blocks,
    get_response_blocks,
    process_ai_query,
    process_channel_suggestions,
    split_section_text,
)


class TestAiHandler:
    """Test cases for AI handler functionality."""

    @patch("apps.slack.common.handlers.ai.process_ai_query")
    @patch("apps.slack.common.handlers.ai.markdown")
    def test_get_blocks_with_successful_response(self, mock_markdown, mock_process_ai_query):
        """Test get_blocks with successful AI response."""
        query = "What is OWASP?"
        ai_response = "OWASP is a security organization..."
        expected_block = {
            "type": "section",
            "text": {"type": "mrkdwn", "text": ai_response},
        }

        mock_process_ai_query.return_value = ai_response
        mock_markdown.return_value = expected_block

        result = get_blocks(query)

        mock_process_ai_query.assert_called_once_with(
            query.strip(), images=None, channel_id=None, is_app_mention=False
        )
        mock_markdown.assert_called_once_with(ai_response)
        assert result == [expected_block]

    @patch("apps.slack.common.handlers.ai.process_ai_query")
    @patch("apps.slack.common.handlers.ai.get_error_blocks")
    def test_get_blocks_with_no_response(self, mock_get_error_blocks, mock_process_ai_query):
        """Test get_blocks when AI returns no response."""
        query = "What is OWASP?"
        error_blocks = [{"type": "section", "text": {"type": "mrkdwn", "text": "Error message"}}]

        mock_process_ai_query.return_value = None
        mock_get_error_blocks.return_value = error_blocks

        result = get_blocks(query)

        mock_process_ai_query.assert_called_once_with(
            query.strip(), images=None, channel_id=None, is_app_mention=False
        )
        mock_get_error_blocks.assert_called_once()
        assert result == error_blocks

    @patch("apps.slack.common.handlers.ai.process_ai_query")
    @patch("apps.slack.common.handlers.ai.get_error_blocks")
    def test_get_blocks_with_empty_response(self, mock_get_error_blocks, mock_process_ai_query):
        """Test get_blocks when AI returns empty response."""
        query = "What is OWASP?"
        error_blocks = [{"type": "section", "text": {"type": "mrkdwn", "text": "Error message"}}]

        mock_process_ai_query.return_value = ""
        mock_get_error_blocks.return_value = error_blocks

        result = get_blocks(query)

        mock_process_ai_query.assert_called_once_with(
            query.strip(), images=None, channel_id=None, is_app_mention=False
        )
        mock_get_error_blocks.assert_called_once()
        assert result == error_blocks

    @patch("apps.slack.common.handlers.ai.process_ai_query")
    @patch("apps.slack.common.handlers.ai.markdown")
    def test_get_blocks_with_images(self, mock_markdown, mock_process_ai_query):
        """Test get_blocks passes images through to process_ai_query."""
        query = "What is in this image?"
        images = ["data:image/png;base64,abc123"]
        ai_response = "The image shows a security dashboard."
        expected_block = {
            "text": {"type": "mrkdwn", "text": ai_response},
            "type": "section",
        }

        mock_process_ai_query.return_value = ai_response
        mock_markdown.return_value = expected_block

        result = get_blocks(query, images=images)

        mock_process_ai_query.assert_called_once_with(
            query.strip(), images=images, channel_id=None, is_app_mention=False
        )
        assert result == [expected_block]

    @patch("apps.ai.flows.process_query")
    def test_process_ai_query_success(self, mock_process_query):
        """Test successful AI query processing."""
        query = "What is OWASP?"
        expected_response = "OWASP is a security organization..."

        mock_process_query.return_value = expected_response

        result = process_ai_query(query)

        mock_process_query.assert_called_once_with(
            query, images=None, channel_id=None, is_app_mention=False
        )
        assert result == expected_response

    @patch("apps.ai.flows.process_query")
    def test_process_ai_query_failure(self, mock_process_query):
        """Test AI query processing failure returns None."""
        query = "What is OWASP?"

        mock_process_query.side_effect = Exception("AI service error")

        result = process_ai_query(query)

        mock_process_query.assert_called_once_with(
            query, images=None, channel_id=None, is_app_mention=False
        )
        assert result is None

    @patch("apps.ai.flows.process_query")
    def test_process_ai_query_returns_none(self, mock_process_query):
        """Test AI query processing when process_query returns None."""
        query = "What is OWASP?"

        mock_process_query.return_value = None

        result = process_ai_query(query)

        mock_process_query.assert_called_once_with(
            query, images=None, channel_id=None, is_app_mention=False
        )
        assert result is None

    @patch("apps.ai.flows.process_query")
    def test_process_ai_query_non_owasp_question(self, mock_process_query):
        """Test AI query processing when question is not OWASP-related."""
        query = "What is the weather today?"

        mock_process_query.return_value = get_default_response()

        result = process_ai_query(query)

        mock_process_query.assert_called_once_with(
            query, images=None, channel_id=None, is_app_mention=False
        )
        assert result == get_default_response()

    @patch("apps.ai.flows.process_query")
    def test_process_ai_query_with_images(self, mock_process_query):
        """Test process_ai_query passes images through to process_query."""
        query = "Describe this image"
        images = ["data:image/jpeg;base64,img_data"]
        expected_response = "The image shows..."

        mock_process_query.return_value = expected_response

        result = process_ai_query(query, images=images)

        mock_process_query.assert_called_once_with(
            query, images=images, channel_id=None, is_app_mention=False
        )
        assert result == expected_response

    @patch("apps.ai.flows.process_query")
    def test_process_ai_query_with_images_and_channel(self, mock_process_query):
        """Test process_ai_query forwards images along with channel_id and is_app_mention."""
        query = "What is this?"
        images = ["data:image/png;base64,abc"]
        channel_id = "C123456"

        mock_process_query.return_value = "Response"

        process_ai_query(query, images=images, channel_id=channel_id, is_app_mention=True)

        mock_process_query.assert_called_once_with(
            query, images=images, channel_id=channel_id, is_app_mention=True
        )

    @patch("apps.slack.common.handlers.ai.markdown")
    def test_get_error_blocks(self, mock_markdown):
        """Test error blocks generation."""
        expected_error_message = (
            "⚠️ Unfortunately, I'm unable to answer your question at this time.\n"
            "Please try again later or contact support if the issue persists."
        )
        expected_block = {
            "type": "section",
            "text": {"type": "mrkdwn", "text": expected_error_message},
        }
        mock_markdown.return_value = expected_block

        result = get_error_blocks()

        mock_markdown.assert_called_once_with(expected_error_message)
        assert result == [expected_block]

    @patch("apps.slack.common.handlers.ai.format_ai_response_for_slack")
    @patch("apps.slack.common.handlers.ai.markdown")
    def test_get_response_blocks_success(self, mock_markdown, mock_format_ai_response):
        """Test get_response_blocks with successful response."""
        response = "Successful response"
        formatted = "Formatted response"
        expected_block = {"type": "section", "text": {"type": "mrkdwn", "text": formatted}}

        mock_format_ai_response.return_value = formatted
        mock_markdown.return_value = expected_block

        result = get_response_blocks(response)

        mock_format_ai_response.assert_called_once_with(response)
        mock_markdown.assert_called_once_with(formatted)
        assert result == [expected_block]

    @patch("apps.slack.common.handlers.ai.get_error_blocks")
    def test_get_response_blocks_empty(self, mock_get_error_blocks):
        """Test get_response_blocks with empty response returns error blocks."""
        error_blocks = [{"type": "section", "text": {"type": "mrkdwn", "text": "Error"}}]
        mock_get_error_blocks.return_value = error_blocks

        assert get_response_blocks("") == error_blocks
        assert get_response_blocks(None) == error_blocks
        assert mock_get_error_blocks.call_count == 2


def test_fenced_content_stays_literal_in_blocks_and_fallback(mocker):
    """Keep fenced source literal in both the visual block and accessible fallback."""
    source = "**literal** <@U123> <!channel> [link](https://example.com)"
    mocker.patch(
        "apps.slack.common.handlers.ai.process_ai_query",
        return_value=f"Before\n```\n{source}\n```\nAfter",
    )
    client = mocker.Mock()
    client.conversations_open.return_value = {"channel": {"id": "D123"}}
    Ai().handler(mocker.Mock(), {"text": "help", "user_id": "U123"}, client)
    posted = client.chat_postMessage.call_args.kwargs
    assert posted["blocks"][1] == {
        "type": "section",
        "text": {"type": "plain_text", "text": source + "\n", "emoji": False},
    }
    assert posted["blocks"][0]["text"]["type"] == "mrkdwn"
    assert "&lt;@U123&gt;" in posted["text"]
    assert "&lt;!channel&gt;" in posted["text"]
    assert "**literal**" in posted["text"]
    assert "[link](https://example.com)" in posted["text"]
    assert posted["mrkdwn"] is False
    assert posted["parse"] == "none"


@pytest.mark.parametrize("sections", [49, 50, 51, 75])
def test_response_block_count_stays_within_slack_limit(sections):
    """Keep up to fifty blocks, replacing overflow with a visible plain-text notice."""
    response = "".join(f"```\n**literal {index}** <@U123>\n```\n" for index in range(sections))
    blocks = get_response_blocks(response)
    assert len(blocks) == min(sections, 50)
    assert blocks[0]["text"]["type"] == "plain_text"
    assert blocks[0]["text"]["text"] == "**literal 0** <@U123>\n"
    if sections > 50:
        assert "truncated" in blocks[-1]["text"]["text"]
        assert blocks[-1]["text"]["type"] == "plain_text"
    else:
        assert blocks[-1]["text"]["text"] == f"**literal {sections - 1}** <@U123>\n"


def test_split_section_text_prefers_line_breaks():
    """Split at the last line break within the limit and hard-split longer lines."""
    assert split_section_text("aaa\nbbb\ncc", limit=5) == ["aaa\n", "bbb\n", "cc"]
    assert split_section_text("abcdefg", limit=3) == ["abc", "def", "g"]


def test_long_section_is_split_within_slack_limit():
    """Split a section longer than Slack's text limit into several blocks."""
    content = "x" * 7000 + "\n"
    blocks = get_response_blocks(f"```\n{content}```")
    assert len(blocks) == 3
    assert all(len(block["text"]["text"]) <= SLACK_SECTION_TEXT_LIMIT for block in blocks)
    assert "".join(block["text"]["text"] for block in blocks) == content


def test_whitespace_only_response_returns_error_blocks(mocker):
    """Return error blocks instead of an empty message when nothing is visible."""
    error = mocker.patch(
        "apps.slack.common.handlers.ai.get_error_blocks", return_value=[{"type": "error"}]
    )
    assert get_response_blocks("```\n   \n```") == [{"type": "error"}]
    error.assert_called_once()


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        ("Hi <!channel>", "Hi &lt;!channel>"),
        ("Hi <!here> and <!everyone>", "Hi &lt;!here> and &lt;!everyone>"),
        (
            "Ping <@U123ABC> or <!subteam^S123|team>",
            "Ping &lt;@U123ABC> or &lt;!subteam^S123|team>",
        ),
    ],
)
def test_response_blocks_do_not_notify_people(response, expected):
    """Model output must not be able to ping a channel, a user or a user group."""
    blocks = get_response_blocks(response)

    assert blocks[0]["text"]["type"] == "mrkdwn"
    assert blocks[0]["text"]["text"] == expected


def test_response_blocks_keep_channel_links_and_urls():
    """Channel suggestions and links produced by the tools must still render."""
    blocks = get_response_blocks(
        "Ask in <#C0CVC19RZ41|contribute> or see <https://owasp.org|OWASP>."
    )

    assert blocks[0]["text"]["text"] == (
        "Ask in <#C0CVC19RZ41|contribute> or see <https://owasp.org|OWASP>."
    )


class TestProcessChannelSuggestions:
    """Test cases for channel suggestions."""

    @patch("apps.ai.flows.suggest_channels")
    def test_returns_suggestions(self, mock_suggest_channels, settings):
        settings.NESTBOT_AI_ASSISTANT_ENABLED = True
        mock_suggest_channels.return_value = "Try <#C111>."

        assert (
            process_channel_suggestions(
                "Hi, I want to contribute.",
                channel_id="C001",
                channel_name="introductions",
                channel_purpose="Say hello.",
            )
            == "Try <#C111>."
        )
        mock_suggest_channels.assert_called_once_with(
            "Hi, I want to contribute.",
            channel_id="C001",
            channel_name="introductions",
            channel_purpose="Say hello.",
        )

    @patch("apps.ai.flows.suggest_channels")
    def test_returns_none_on_failure(self, mock_suggest_channels, settings):
        settings.NESTBOT_AI_ASSISTANT_ENABLED = True
        mock_suggest_channels.side_effect = Exception("AI service error")

        assert process_channel_suggestions("Hi", channel_id="C001") is None

    @patch("apps.ai.flows.suggest_channels")
    def test_returns_none_when_disabled(self, mock_suggest_channels, settings):
        settings.NESTBOT_AI_ASSISTANT_ENABLED = False

        assert process_channel_suggestions("Hi", channel_id="C001") is None
        mock_suggest_channels.assert_not_called()
