from pathlib import Path

import environ

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent.parent
env = environ.Env()
# the .env file is at the repository root, two levels above services/jobs (M2.1)
environ.Env.read_env(BASE_DIR.parent.parent / ".env")


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/6.1/howto/deployment/checklist/

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = env("SECRET_KEY")

# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = env.bool("DEBUG", default=False)

ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=["http://localhost:5173"])
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=["http://localhost:5173"])

# HTTPS (A3.2). In production the reverse proxy (Caddy) ends the TLS connection and forwards
# plain HTTP to Django with the header X-Forwarded-Proto. HTTPS_ONLY=true then makes Django
# trust that header, redirect any plain-HTTP request and send cookies and HSTS over HTTPS only.
# It is off by default so that local development and the tests work on http://localhost.
HTTPS_ONLY = env.bool("HTTPS_ONLY", default=False)
if HTTPS_ONLY:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = env.int("SECURE_HSTS_SECONDS", default=31536000)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_CONTENT_TYPE_NOSNIFF = True

# Calls between services (M1.1): the shared secret sent in the X-Service-Token header.
# Empty means "not configured", and then every internal endpoint answers 403.
INTERNAL_SERVICE_TOKEN = env("INTERNAL_SERVICE_TOKEN", default="")

# Application definition

INSTALLED_APPS = [
    # No accounts and no admin since M3.1: the users live in the auth service (which has no
    # admin page either). django.contrib.auth stays only for DRF's AnonymousUser and permissions.
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "corsheaders",
    # workers left for the workers service in M3.2: reached through apps/jobs/clients.py.
    "apps.jobs",
    "apps.reviews",
]

MIDDLEWARE = [
    "sanaa_common.middleware.RequestIdMiddleware",  # first, so every log line has the id (M1.1)
    "corsheaders.middleware.CorsMiddleware",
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


# Database
# https://docs.djangoproject.com/en/6.1/ref/settings/#databases

DATABASES = {"default": env.db("DATABASE_URL")}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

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
# https://docs.djangoproject.com/en/6.1/topics/i18n/

LANGUAGE_CODE = "en-us"

TIME_ZONE = "Africa/Algiers"

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.1/howto/static-files/

STATIC_URL = "static/"
MEDIA_URL = "media/"
MEDIA_ROOT = env.path("MEDIA_ROOT", default=BASE_DIR / "media")

REST_FRAMEWORK = {
    # M3.1: the user comes from the token alone (no users table here); auth signs the tokens.
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTStatelessUserAuthentication"
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "sanaa_common.exception_handler.exception_handler",
}
# RS256 (M3.1): this service only verifies tokens, with the public key (added by prod.py,
# dev.py or test.py). TokenUser turns the user id of the token back into a number.
SIMPLE_JWT = {
    "ALGORITHM": "RS256",
    "TOKEN_USER_CLASS": "sanaa_common.authentication.TokenUser",
}
JWT_PUBLIC_KEY_FILE = env("JWT_PUBLIC_KEY_FILE", default="")

# Where the other services are (M5.4): asked to Consul by name (sanaa_common.discovery), so
# no address is written here or in a compose file. CONSUL_HOST is "consul" in Docker and the
# S1 address on the servers.
CONSUL_HOST = env("CONSUL_HOST", default="")
CONSUL_PORT = env.int("CONSUL_PORT", default=8500)
# Only without Consul (a service run alone outside Docker; the tests set it themselves):
# SERVICE_URLS=auth=<base URL of auth>,workers=<base URL of workers> in .env.
SERVICE_URLS = env.dict("SERVICE_URLS", default={})

# RabbitMQ (M4.1): where the publish_outbox command sends the events, for example
# amqp://sanaa:<password>@rabbitmq:5672/sanaa (the user and virtual host of M2.3). Only that
# command uses it: the API itself never talks to RabbitMQ.
RABBITMQ_URL = env("RABBITMQ_URL", default="")

# Logging (M1.1): every line carries the request id set by sanaa_common.middleware.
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
    # Replace Django's own console handler, so its lines are not printed twice.
    "loggers": {
        "django": {"handlers": ["console"], "level": "INFO", "propagate": False},
        # pika logs each step of a connection, and a traceback for each failed one (every 2 s
        # while RabbitMQ is down). The outbox logs one line per failure itself (M4.1).
        "pika": {"level": "CRITICAL"},
    },
}
