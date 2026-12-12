"""Settings for running commands on a developer's machine (the default of manage.py).

With JWT_PRIVATE_KEY_FILE and JWT_PUBLIC_KEY_FILE set, the real local keys are used.
Without them (in CI, for makemigrations or the schema check), the public TEST keys are used:
tokens signed with them prove nothing, so this never replaces prod.py on a server.
"""

from sanaa_common.jwt_keys import signing_key_from_file, verifying_key_from_file
from sanaa_common.testing import TEST_SIMPLE_JWT

from .base import *  # noqa: F403
from .base import JWT_PRIVATE_KEY_FILE, JWT_PUBLIC_KEY_FILE, SIMPLE_JWT

DEBUG = True

if JWT_PRIVATE_KEY_FILE and JWT_PUBLIC_KEY_FILE:
    SIMPLE_JWT = {
        **SIMPLE_JWT,
        "SIGNING_KEY": signing_key_from_file(JWT_PRIVATE_KEY_FILE),
        "VERIFYING_KEY": verifying_key_from_file(JWT_PUBLIC_KEY_FILE),
    }
else:
    SIMPLE_JWT = {**SIMPLE_JWT, **TEST_SIMPLE_JWT}
