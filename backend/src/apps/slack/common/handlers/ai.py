"""Handler for AI-powered Slack functionality."""

from __future__ import annotations

import logging

from django.conf import settings

from apps.slack.blocks import markdown
from apps.slack.utils import format_ai_response_for_slack
from apps.slack.utils.format import neutralize_mentions, split_fenced_sections

logger = logging.getLogger(__name__)
MAX_MESSAGE_BLOCKS = 50
SLACK_SECTION_TEXT_LIMIT = 3000


def split_section_text(text: str, limit: int = SLACK_SECTION_TEXT_LIMIT) -> list[str]:
    """Split text into chunks within Slack's section text limit, preferring line breaks.

    Args:
        text (str): The section text to split.
        limit (int): The maximum number of characters per chunk.

    Returns:
        list[str]: Text chunks that each fit within the limit.

    """
    chunks = []
    while len(text) > limit:
        cut = text.rfind("\n", 0, limit)
        cut = cut + 1 if cut > 0 else limit
        chunks.append(text[:cut])
        text = text[cut:]
    if text:
        chunks.append(text)
    return chunks


def get_blocks(
    query: str,
    images: list[str] | None = None,
    channel_id: str | None = None,
    *,
    is_app_mention: bool = False,
) -> list[dict]:
    """Get AI response blocks.

    Args:
        query (str): The user's question.
        images (list[str] | None): A list of base64 encoded image data URIs.
        channel_id (str | None): The Slack channel ID where the query originated.
        is_app_mention (bool): Whether this is an explicit app mention.

    Returns:
        list: A list of Slack blocks representing the AI response.

    """
    if not settings.NESTBOT_AI_ASSISTANT_ENABLED:
        return [markdown("NestBot AI assistant is currently disabled.")]

    ai_response = process_ai_query(
        query.strip(), images=images, channel_id=channel_id, is_app_mention=is_app_mention
    )
    return get_response_blocks(ai_response)


def get_response_blocks(response: str | None) -> list[dict]:
    """Get Slack blocks for an already generated AI response.

    Args:
        response (str | None): The AI's generated response.

    Returns:
        list: A list of Slack blocks representing the AI response.

    """
    if not response:
        return get_error_blocks()
    blocks: list[dict] = []
    for fenced, content in split_fenced_sections(response):
        if not content.strip():
            continue
        if fenced:
            blocks.extend(
                {"type": "section", "text": {"type": "plain_text", "text": chunk, "emoji": False}}
                for chunk in split_section_text(content)
            )
        else:
            blocks.extend(
                markdown(chunk)
                for chunk in split_section_text(
                    neutralize_mentions(format_ai_response_for_slack(content))
                )
            )
    if not blocks:
        return get_error_blocks()
    if len(blocks) > MAX_MESSAGE_BLOCKS:
        return [
            *blocks[: MAX_MESSAGE_BLOCKS - 1],
            {
                "type": "section",
                "text": {
                    "type": "plain_text",
                    "text": (
                        "Response truncated. Ask a more specific question "
                        "for the remaining details."
                    ),
                    "emoji": False,
                },
            },
        ]
    return blocks


def process_ai_query(
    query: str,
    images: list[str] | None = None,
    channel_id: str | None = None,
    *,
    is_app_mention: bool = False,
) -> str | None:
    """Process the AI query using CrewAI flow.

    Args:
        query (str): The user's question.
        images (list[str] | None): A list of base64 encoded image data URIs.
        channel_id (str | None): The Slack channel ID where the query originated.
        is_app_mention (bool): Whether this is an explicit app mention.

    Returns:
        str | None: The AI response, None if error occurred or should be skipped.

    """
    if not settings.NESTBOT_AI_ASSISTANT_ENABLED:
        return None

    try:
        from apps.ai.flows import process_query

        return process_query(
            query, images=images, channel_id=channel_id, is_app_mention=is_app_mention
        )
    except Exception:
        logger.exception("Failed to process AI query")
        return None


def process_channel_suggestions(
    text: str,
    channel_id: str,
    channel_name: str = "",
    channel_purpose: str = "",
) -> str | None:
    """Suggest better-suited Slack channels for a message using the CrewAI flow.

    Args:
        text (str): The message text.
        channel_id (str): The Slack ID of the channel the message was posted in.
        channel_name (str): The name of that channel.
        channel_purpose (str): What that channel is for.

    Returns:
        str | None: The suggestion message, None if nothing matched or an error occurred.

    """
    if not settings.NESTBOT_AI_ASSISTANT_ENABLED:
        return None

    try:
        from apps.ai.flows import suggest_channels

        return suggest_channels(
            text,
            channel_id=channel_id,
            channel_name=channel_name,
            channel_purpose=channel_purpose,
        )
    except Exception:
        logger.exception("Failed to suggest channels for a message")
        return None


def get_error_blocks() -> list[dict]:
    """Get error response blocks.

    Returns:
        list: A list of Slack blocks with error message.

    """
    return [
        markdown(
            "⚠️ Unfortunately, I'm unable to answer your question at this time.\n"
            "Please try again later or contact support if the issue persists."
        )
    ]


def get_default_response() -> str:
    """Get default response for non-OWASP questions.

    Returns:
        str: A default response for non-OWASP questions.

    """
    return "Please ask questions related to OWASP."
