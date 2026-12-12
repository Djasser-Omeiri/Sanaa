"""Settings for pytest: always the public TEST keys, so make_token works in every service."""

from sanaa_common.testing import TEST_SIMPLE_JWT

from .base import *  # noqa: F403
from .base import SIMPLE_JWT

DEBUG = False
SIMPLE_JWT = {**SIMPLE_JWT, **TEST_SIMPLE_JWT}
# Fast password hashing in tests only (the real hasher is deliberately slow).
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
