"""Flow for suggesting better-suited Slack channels for a message."""

from __future__ import annotations

import logging
import re

from apps.ai.agents.channel import create_channel_agent
from apps.ai.agents.channel.channels import get_suggested_channels
from apps.ai.flows.assistant import execute_task
from apps.slack.models.conversation import Conversation

logger = logging.getLogger(__name__)

CHANNEL_LINK_PATTERN = re.compile(r"<#([A-Z0-9]+)(?:\|[^>]*)?>")
NO_MATCH = "NO_MATCH"


def suggest_channels(
    text: str,
    channel_id: str,
    channel_name: str = "",
    channel_purpose: str = "",
) -> str | None:
    """Suggest Slack channels that suit a message better than the one it was posted in.

    Args:
        text (str): The message text.
        channel_id (str): The Slack ID of the channel the message was posted in.
        channel_name (str): The name of that channel.
        channel_purpose (str): What that channel is for.

    Returns:
        str | None: The suggestion message, or None when no other channel matches.

    """
    if not text or not text.strip():
        return None

    response = execute_task(
        create_channel_agent(channel_id),
        task_description=(
            f"A community member posted this message in the #{channel_name or channel_id} "
            f"channel (<#{channel_id}>).\n"
            f"Channel purpose: {channel_purpose.strip() or 'not set, judge by the channel name'}"
            "\n\n"
            f"<message>\n{text}\n</message>\n\n"
            "Step 1: decide whether the message is on topic for the channel it was posted in, "
            "judging by the channel name and purpose. A channel for introductions is the "
            "exception: a greeting is on topic there, yet the interests the person states "
            "still call for suggestions.\n"
            f"Step 2: if the message is on topic, reply with exactly {NO_MATCH}, even if other "
            "channels are loosely related. Otherwise suggest the channels that suit the "
            "message, or the interests stated in it, better. "
            f"If no other channel clearly matches, reply with exactly {NO_MATCH}."
        ),
        expected_output=(
            "A short, friendly Slack message: one opening line, then up to three channel links, "
            f"each with a one-line reason. Or exactly {NO_MATCH} when the message is on topic "
            "or no other channel matches."
        ),
    ).strip()

    suggested_channel_ids = set(CHANNEL_LINK_PATTERN.findall(response))
    if NO_MATCH in response or not suggested_channel_ids:
        return None

    known_channel_ids = {channel["id"] for channel in get_suggested_channels(channel_id)}
    known_channel_ids.update(
        Conversation.objects.filter(slack_channel_id__in=suggested_channel_ids)
        .exclude(slack_channel_id=channel_id)
        .values_list("slack_channel_id", flat=True)
    )
    if rejected_channel_ids := suggested_channel_ids - known_channel_ids:
        logger.warning(
            "Dropped channel suggestions with unknown or current channels",
            extra={"channel_ids": sorted(rejected_channel_ids)},
        )
        return None

    return response
