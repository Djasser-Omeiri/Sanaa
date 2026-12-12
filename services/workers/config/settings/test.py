"""Settings for pytest: the public TEST key, so tokens from make_token are accepted (M3.2)."""

from sanaa_common.testing import TEST_PUBLIC_KEY

from .base import *  # noqa: F403
from .base import SIMPLE_JWT

DEBUG = False
SIMPLE_JWT = {**SIMPLE_JWT, "VERIFYING_KEY": TEST_PUBLIC_KEY}
