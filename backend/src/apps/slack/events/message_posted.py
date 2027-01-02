"""Slack message event template."""

import logging
from datetime import timedelta

import django_rq
from django.conf import settings

from apps.ai.common.constants import QUEUE_RESPONSE_TIME_MINUTES
from apps.slack.common.question_detector import QuestionDetector
from apps.slack.events.event import EventBase
from apps.slack.models import Conversation, Member, Message
from apps.slack.services.message_auto_reply import (
    generate_ai_reply_if_unanswered,
    suggest_channels_for_message,
)

logger = logging.getLogger(__name__)


class MessagePosted(EventBase):
    """Handles new messages posted in channels."""

    event_type = "message"

    def __init__(self):
        """Initialize MessagePosted event handler."""
        self._question_detector: QuestionDetector | None = None

    @property
    def question_detector(self) -> QuestionDetector:
        """Create provider clients only when an enabled channel needs detection."""
        if self._question_detector is None:
            self._question_detector = QuestionDetector()
        return self._question_detector

    def get_reply_job(self, conversation: Conversation, text: str):
        """Return the delayed job that replies to a message, if the channel calls for one.

        A monitored channel gets channel suggestions for every message instead of answers
        to questions, so a message never receives both replies.
        """
        if conversation.is_nest_bot_channel_suggestions_enabled:
            return suggest_channels_for_message if text.strip() else None

        if conversation.is_nest_bot_assistant_enabled:
            if self.question_detector.is_owasp_question(text):
                return generate_ai_reply_if_unanswered
            return None

        logger.warning("Assistant and channel suggestions are not enabled.")
        return None

    def handle_event(self, event, client):
        """Handle an incoming message event."""
        if event.get("subtype") or event.get("bot_id"):
            logger.info("Ignored message due to subtype, bot_id, or thread_ts.")
            return

        if event.get("thread_ts"):
            try:
                Message.objects.filter(
                    slack_message_id=event.get("thread_ts"),
                    conversation__slack_channel_id=event.get("channel"),
                ).update(has_replies=True)
            except Message.DoesNotExist:
                logger.warning("Thread message not found.")
            return

        if not settings.NESTBOT_AI_ASSISTANT_ENABLED:
            return

        channel_id = event.get("channel")
        user_id = event.get("user")
        text = event.get("text", "")

        try:
            conversation = Conversation.objects.get(slack_channel_id=channel_id)
        except Conversation.DoesNotExist:
            logger.warning("Conversation not found.")
            return

        if not (job := self.get_reply_job(conversation, text)):
            return

        try:
            author = Member.objects.get(slack_user_id=user_id, workspace=conversation.workspace)
        except Member.DoesNotExist:
            user_info = client.users_info(user=user_id)
            author = Member.update_data(user_info["user"], conversation.workspace, save=True)
            logger.info("Created new member")

        message = Message.update_data(
            data=event, conversation=conversation, author=author, save=True
        )

        django_rq.get_queue("ai").enqueue_in(
            timedelta(minutes=QUEUE_RESPONSE_TIME_MINUTES),
            job,
            message.id,
        )
