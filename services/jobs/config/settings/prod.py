"""Production settings. The public key file is required (M3.1)."""

from sanaa_common.jwt_keys import verifying_key_from_file

from .base import *  # noqa: F403
from .base import JWT_PUBLIC_KEY_FILE, SIMPLE_JWT

DEBUG = False
SIMPLE_JWT = {**SIMPLE_JWT, "VERIFYING_KEY": verifying_key_from_file(JWT_PUBLIC_KEY_FILE)}
