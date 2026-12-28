"""OWASP Nest staging configuration."""

import sentry_sdk
from configurations import values

from settings.base import Base
from settings.values import OptionalSecretValue


class Staging(Base):
    """Staging configuration."""

    sentry_sdk.init(
        dsn=values.SecretValue(environ_name="SENTRY_DSN"),
        environment=Base.ENVIRONMENT.lower(),
        profile_lifecycle="trace",
        profile_session_sample_rate=0.5,
        release=Base.RELEASE_VERSION,
        traces_sample_rate=0.5,
    )

    AWS_STORAGE_BUCKET_NAME = values.Value(environ_name="AWS_STORAGE_BUCKET_NAME")
    AWS_S3_CUSTOM_DOMAIN = f"{AWS_STORAGE_BUCKET_NAME}.s3.amazonaws.com"
    AWS_S3_OBJECT_PARAMETERS = {
        "CacheControl": "max-age=86400",
    }
    AWS_LOCATION = "static"

    # Static files (CSS, JavaScript, Images)
    STATIC_URL = f"https://{AWS_S3_CUSTOM_DOMAIN}/{AWS_LOCATION}/"
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3.S3Storage",
        },
        "staticfiles": {
            "BACKEND": "storages.backends.s3.S3Storage",
        },
    }

    APP_NAME = "OWASP Nest Staging"
    SITE_NAME = "nest.owasp.dev"
    SITE_URL = f"https://{SITE_NAME}"

    ALLOWED_ORIGINS = values.ListValue(environ_name="ALLOWED_ORIGINS", default=[SITE_URL])
    CORS_ALLOWED_ORIGINS = ALLOWED_ORIGINS
    CSRF_TRUSTED_ORIGINS = ALLOWED_ORIGINS

    IS_STAGING_ENVIRONMENT = True
    NESTBOT_AI_ASSISTANT_ENABLED = values.BooleanValue(default=True)

    # Slack is served by the dedicated NestBot service (settings.nestbot); keep it off here
    # until the routing cutover lands.
    SLACK_BOT_TOKEN = OptionalSecretValue(environ=False)
    SLACK_COMMANDS_ENABLED = False
    SLACK_EVENTS_ENABLED = False
    SLACK_SIGNING_SECRET = OptionalSecretValue(environ=False)
    # owasp-nest.slack.com.
    SLACK_WORKSPACE_ID = values.Value("T09CFUJBUDT")
