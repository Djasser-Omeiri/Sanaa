"""Settings used in Docker with gunicorn (M3.1). Both key files are required."""

from sanaa_common.jwt_keys import signing_key_from_file, verifying_key_from_file

from .base import *  # noqa: F403
from .base import JWT_PRIVATE_KEY_FILE, JWT_PUBLIC_KEY_FILE, SIMPLE_JWT

DEBUG = False

# Stops at startup with a clear message when a key file is missing or wrong.
SIMPLE_JWT = {
    **SIMPLE_JWT,
    "SIGNING_KEY": signing_key_from_file(JWT_PRIVATE_KEY_FILE),
    "VERIFYING_KEY": verifying_key_from_file(JWT_PUBLIC_KEY_FILE),
}
