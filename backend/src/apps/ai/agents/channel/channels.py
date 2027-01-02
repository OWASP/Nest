"""Slack channels NestBot can suggest to people posting in a monitored channel."""

from apps.slack.models.conversation import Conversation


def get_suggested_channels(channel_id: str) -> list[dict[str, str]]:
    """Return the channels NestBot can suggest for a message posted in a channel.

    A channel can be suggested when it has a NestBot description (set in Django admin), is
    public and not archived, and is in the same workspace as the monitored channel.

    Args:
        channel_id (str): The Slack ID of the channel the message was posted in, which is
            never suggested.

    Returns:
        list[dict[str, str]]: The Slack channel ID, name, and description of each channel.

    """
    return [
        {
            "description": conversation.nest_bot_description.strip(),
            "id": conversation.slack_channel_id,
            "name": conversation.name,
        }
        for conversation in Conversation.objects.filter(
            is_archived=False,
            is_private=False,
            workspace__channels__slack_channel_id=channel_id,
        )
        .exclude(nest_bot_description="")
        .exclude(slack_channel_id=channel_id)
        .order_by("name")
    ]
