"""NestBot service configuration."""

from configurations import values

from settings.production import Production as BaseProduction
from settings.staging import Staging as BaseStaging


class Production(BaseProduction):
    """Serve Slack from the dedicated production NestBot service.

    The AI assistant stays off: NESTBOT_AI_ASSISTANT_ENABLED defaults to False in production.
    """

    SLACK_BOT_TOKEN = values.SecretValue()
    SLACK_SIGNING_SECRET = values.SecretValue()


class Staging(BaseStaging):
    """Enable Slack only in the dedicated staging NestBot service."""

    SLACK_BOT_TOKEN = values.SecretValue()
    SLACK_COMMANDS_ENABLED = True
    SLACK_EVENTS_ENABLED = True
    SLACK_SIGNING_SECRET = values.SecretValue()
