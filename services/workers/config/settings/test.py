"""Settings for pytest: the public TEST key, so tokens from make_token are accepted (M3.2)."""

from sanaa_common.testing import TEST_PUBLIC_KEY

from .base import *  # noqa: F403
from .base import SIMPLE_JWT

DEBUG = False
SIMPLE_JWT = {**SIMPLE_JWT, "VERIFYING_KEY": TEST_PUBLIC_KEY}
# The tests never ask Consul, even when .env sets CONSUL_HOST (M5.4): the client tests give
# SERVICE_URLS themselves.
CONSUL_HOST = ""
