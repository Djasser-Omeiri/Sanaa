"""Minimal Django settings to test the library alone: no service, no PostgreSQL."""

from sanaa_common.testing import TEST_SIMPLE_JWT

SECRET_KEY = "only-for-the-library-tests"
DEBUG = False
ALLOWED_HOSTS = ["testserver"]
USE_TZ = True
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "rest_framework",
    "drf_spectacular",
]
MIDDLEWARE = ["sanaa_common.middleware.RequestIdMiddleware"]
ROOT_URLCONF = "tests.urls"
REST_FRAMEWORK = {
    # The services verify tokens without a users table (section 7 step 1).
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTStatelessUserAuthentication"
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "sanaa_common.exception_handler.exception_handler",
}
SIMPLE_JWT = TEST_SIMPLE_JWT
INTERNAL_SERVICE_TOKEN = "test-internal-token"
SERVICE_URLS = {"workers": "http://workers.test:8002"}
