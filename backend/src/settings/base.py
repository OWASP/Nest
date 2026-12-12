"""OWASP Nest base configuration."""

import os
import ssl
from pathlib import Path

from configurations import Configuration, values

from settings.values import OptionalSecretValue


class Base(Configuration):
    """Base configuration."""

    BASE_DIR = Path(__file__).resolve().parent.parent.parent

    ENVIRONMENT = os.environ.get("DJANGO_CONFIGURATION", "Local")

    ALLOWED_HOSTS = values.ListValue()
    AUTH_USER_MODEL = "nest.User"
    CORS_ALLOW_CREDENTIALS = True
    DEBUG = False
    GITHUB_APP_ID = None
    GITHUB_APP_INSTALLATION_ID = None
    IS_E2E_ENVIRONMENT = False
    IS_LOCAL_ENVIRONMENT = False
    IS_FUZZ_ENVIRONMENT = False
    IS_PRODUCTION_ENVIRONMENT = False
    IS_STAGING_ENVIRONMENT = False
    IS_TEST_ENVIRONMENT = False

    RELEASE_VERSION = values.Value(environ_name="RELEASE_VERSION")

    CSRF_COOKIE_SAMESITE = "Strict"
    CSRF_COOKIE_SECURE = True
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_NAME = "nest.session-id"
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = True

    SITE_NAME = "localhost"
    SITE_URL = "http://localhost:8000"

    DEFAULT_FROM_EMAIL = "OWASP Nest <nest@owasp.org>"

    DJANGO_APPS = (
        "django.contrib.admin",
        "django.contrib.auth",
        "django.contrib.contenttypes",
        "django.contrib.messages",
        "django.contrib.postgres",
        "django.contrib.sessions",
        "django.contrib.staticfiles",
    )

    THIRD_PARTY_APPS = (
        "algoliasearch_django",
        "corsheaders",
        "django_rq",
        "ninja",
        "storages",
    )

    LOCAL_APPS = (
        "apps.ai",
        "apps.api",
        "apps.common",
        "apps.core",
        "apps.github",
        "apps.mentorship",
        "apps.nest",
        "apps.owasp",
        "apps.sitemap",
        "apps.slack",
    )

    INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

    LOGGING = {
        "version": 1,
        "disable_existing_loggers": False,
        "handlers": {
            "console": {
                "level": "DEBUG",
                "class": "logging.StreamHandler",
            },
        },
        "loggers": {
            "django": {
                "handlers": ["console"],
                "level": "INFO",
                "propagate": True,
            },
        },
    }

    MIDDLEWARE = [
        "corsheaders.middleware.CorsMiddleware",
        "django.middleware.security.SecurityMiddleware",
        "django.contrib.sessions.middleware.SessionMiddleware",
        "django.middleware.common.CommonMiddleware",
        "apps.common.middlewares.csrf_referer_fallback.CsrfRefererFallbackMiddleware",
        "django.middleware.csrf.CsrfViewMiddleware",
        "apps.common.middlewares.block_null_characters.BlockNullCharactersMiddleware",
        "django.contrib.auth.middleware.AuthenticationMiddleware",
        "django.contrib.messages.middleware.MessageMiddleware",
    ]

    ROOT_URLCONF = "settings.urls"

    TEMPLATES = [
        {
            "BACKEND": "django.template.backends.django.DjangoTemplates",
            "DIRS": [BASE_DIR / "templates"],
            "APP_DIRS": True,
            "OPTIONS": {
                "context_processors": [
                    "django.template.context_processors.debug",
                    "django.template.context_processors.request",
                    "django.contrib.auth.context_processors.auth",
                    "django.contrib.messages.context_processors.messages",
                ],
            },
        },
    ]

    WSGI_APPLICATION = "wsgi.application"

    ALGOLIA_APPLICATION_ID = values.SecretValue(environ_name="ALGOLIA_APPLICATION_ID")
    ALGOLIA_EXCLUDED_LOCAL_INDEX_NAMES = values.Value(
        environ_name="ALGOLIA_EXCLUDED_LOCAL_INDEX_NAMES"
    )
    ALGOLIA_WRITE_API_KEY = values.SecretValue(environ_name="ALGOLIA_WRITE_API_KEY")

    ALGOLIA = {
        "API_KEY": ALGOLIA_WRITE_API_KEY,
        "APPLICATION_ID": ALGOLIA_APPLICATION_ID,
        "INDEX_PREFIX": ENVIRONMENT.lower(),
    }

    # Search backend switch. "algolia" keeps the current behaviour, "meilisearch" is
    # the proof of concept for the Algolia migration.
    SEARCH_BACKEND = values.Value(environ_name="SEARCH_BACKEND", default="algolia")
    MEILISEARCH_API_KEY = OptionalSecretValue(environ_name="MEILISEARCH_API_KEY")
    MEILISEARCH_URL = values.Value(environ_name="MEILISEARCH_URL", default="")
    SEARCH_GEOIP_DB_PATH = values.Value(environ_name="SEARCH_GEOIP_DB_PATH", default="")
    SEARCH_GEOIP_ENABLED = values.BooleanValue(environ_name="SEARCH_GEOIP_ENABLED", default=False)

    API_PAGE_SIZE = 100
    API_CACHE_PREFIX = "api-response"
    API_CACHE_TIME_SECONDS = 86400  # 24 hours.
    NINJA_PAGINATION_CLASS = "apps.api.rest.v0.pagination.CustomPagination"
    NINJA_PAGINATION_PER_PAGE = API_PAGE_SIZE

    REDIS_HOST = values.SecretValue(environ_name="REDIS_HOST")
    REDIS_PASSWORD = values.SecretValue(environ_name="REDIS_PASSWORD")
    REDIS_AUTH_ENABLED = values.BooleanValue(environ_name="REDIS_AUTH_ENABLED", default=True)
    REDIS_USE_TLS = values.BooleanValue(environ_name="REDIS_USE_TLS", default=False)
    REDIS_CACHE_OPTIONS: dict = {
        "CLIENT_CLASS": "django_redis.client.DefaultClient",
        **(
            {"CONNECTION_POOL_KWARGS": {"ssl_cert_reqs": ssl.CERT_REQUIRED}}
            if REDIS_USE_TLS
            else {}
        ),
        **({"PASSWORD": str(REDIS_PASSWORD)} if REDIS_AUTH_ENABLED else {}),
    }

    CACHES = {
        "default": {
            "BACKEND": "django_redis.cache.RedisCache",
            "LOCATION": f"{'rediss' if REDIS_USE_TLS else 'redis'}://{REDIS_HOST}:6379",
            "OPTIONS": REDIS_CACHE_OPTIONS,
            "TIMEOUT": 300,
        }
    }

    RQ_QUEUE_OPTIONS: dict = {
        "HOST": REDIS_HOST,
        "PORT": 6379,
        "PASSWORD": REDIS_PASSWORD,
        "DB": 1,
        "DEFAULT_TIMEOUT": 300,
        **({"SSL": True, "SSL_CERT_REQS": "required"} if REDIS_USE_TLS else {}),
    }

    RQ_QUEUES = {
        "ai": RQ_QUEUE_OPTIONS,
        "emails": RQ_QUEUE_OPTIONS,
    }

    # Database
    # https://docs.djangoproject.com/en/5.1/ref/settings/#databases
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": values.Value(environ_name="DB_NAME"),
            "USER": values.Value(environ_name="DB_USER"),
            "PASSWORD": values.SecretValue(environ_name="DB_PASSWORD"),
            "HOST": values.Value(environ_name="DB_HOST"),
            "PORT": values.Value(environ_name="DB_PORT"),
        },
    }

    # Password validation
    # https://docs.djangoproject.com/en/5.1/ref/settings/#auth-password-validators
    AUTH_PASSWORD_VALIDATORS = [
        {
            "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
        },
        {
            "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        },
        {
            "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
        },
        {
            "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
        },
    ]

    # Internationalization
    # https://docs.djangoproject.com/en/5.1/topics/i18n/

    LANGUAGE_CODE = "en-us"

    TIME_ZONE = "UTC"

    USE_I18N = True

    USE_TZ = True

    STATICFILES_DIRS = [
        BASE_DIR / "static",
    ]
    # Static files (CSS, JavaScript, Images)
    # https://docs.djangoproject.com/en/5.1/howto/static-files/
    STATIC_URL = "static/"

    # Default primary key field type
    # https://docs.djangoproject.com/en/5.1/ref/settings/#default-auto-field
    DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

    # SECURITY WARNING: keep the secret key used in production secret!
    SECRET_KEY = values.SecretValue()

    # https://docs.djangoproject.com/en/5.1/ref/settings/#data-upload-max-number-fields
    DATA_UPLOAD_MAX_NUMBER_FIELDS = 15000

    STATIC_ROOT = BASE_DIR / "staticfiles"

    OPEN_AI_SECRET_KEY = values.SecretValue(environ_name="OPEN_AI_SECRET_KEY")

    CERTIFICATE_PROVIDER = "local"

    SLACK_BOT_TOKEN = OptionalSecretValue()
    SLACK_COMMANDS_ENABLED = True
    SLACK_EVENTS_ENABLED = True
    SLACK_SIGNING_SECRET = OptionalSecretValue()

    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = False
