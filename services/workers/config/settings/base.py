"""Settings of the workers service (M3.2): trades, worker profiles, portfolio posts and their
photos, the staff moderation of posts and the search of workers.

Workers owns this data alone, in its own database (workers-db). It never signs tokens: it
verifies the tokens of the auth service with the public key, without calling auth. Its only
call to another service is GET /internal/users on auth, for the names of a page of workers.
"""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent
env = environ.Env()
# The .env file is at the repository root, two levels above services/workers.
environ.Env.read_env(BASE_DIR.parent.parent / ".env")

SECRET_KEY = env("SECRET_KEY")  # also signs the photo links (sanaa_common.photo_urls)
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])
# CORS is answered by Traefik (M5.5, infra/traefik/dynamic.yml): no CORS code here.
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=["http://localhost:5173"])
SECURE_CONTENT_TYPE_NOSNIFF = True

# Calls between services (M1.1): sent to auth, and checked on the /internal/ endpoints.
INTERNAL_SERVICE_TOKEN = env("INTERNAL_SERVICE_TOKEN", default="")

INSTALLED_APPS = [
    # No users table and no admin: the users live in the auth service (M3.1).
    # django.contrib.auth stays only for DRF's AnonymousUser and permissions.
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "apps.workers",
]

MIDDLEWARE = [
    "sanaa_common.middleware.RequestIdMiddleware",  # first, so every log line has the id
    "sanaa_common.middleware.InstanceHeaderMiddleware",  # M5.3: shows which instance answered
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {"default": env.db("DATABASE_URL")}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Africa/Algiers"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
# The portfolio photos (M3.2, step 3). In Docker this folder is the workers-media volume,
# mounted by every instance of workers. There is no /media/ route: a photo is served only
# through its signed link, /api/v1/photos/post/{token} (GP task A3.2).
MEDIA_URL = "media/"
MEDIA_ROOT = env.path("MEDIA_ROOT", default=BASE_DIR / "media")

REST_FRAMEWORK = {
    # The user comes from the token alone (no users table here); auth signs the tokens.
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTStatelessUserAuthentication"
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "sanaa_common.exception_handler.exception_handler",
}
# RS256: this service only verifies tokens, with the public key (added by prod.py, dev.py
# or test.py). TokenUser turns the user id of the token back into a number.
SIMPLE_JWT = {
    "ALGORITHM": "RS256",
    "TOKEN_USER_CLASS": "sanaa_common.authentication.TokenUser",
}
JWT_PUBLIC_KEY_FILE = env("JWT_PUBLIC_KEY_FILE", default="")

# Where the other services are (M5.4; workers calls only auth, for the names): asked to
# Consul by name (sanaa_common.discovery), so no address is written here or in a compose
# file. CONSUL_HOST is "consul" in Docker and the S1 address on the servers.
CONSUL_HOST = env("CONSUL_HOST", default="")
CONSUL_PORT = env.int("CONSUL_PORT", default=8500)
# Only without Consul (a service run alone outside Docker; the tests set it themselves):
# SERVICE_URLS=auth=<base URL of auth> in .env.
SERVICE_URLS = env.dict("SERVICE_URLS", default={})

SPECTACULAR_SETTINGS = {"TITLE": "SANAA workers service", "VERSION": "1.0.0"}

# The consumer reads workers.q; the API never talks to RabbitMQ. Consul replaces the broker
# address in M5.4.
RABBITMQ_URL = env("RABBITMQ_URL", default="")


LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"request_id": {"()": "sanaa_common.middleware.RequestIdLogFilter"}},
    "formatters": {
        "default": {
            "format": "%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["request_id"],
            "formatter": "default",
        },
    },
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
    "loggers": {
        "django": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "pika": {"level": "CRITICAL"},
    },
}
