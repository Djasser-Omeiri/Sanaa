"""Settings for a developer's machine (the default of manage.py and wsgi.py).

With JWT_PUBLIC_KEY_FILE set (as in docker compose), tokens of the local auth service are
accepted. Without it (in CI, for makemigrations or the schema check), the public TEST key is
used: tokens signed with it prove nothing, so this never replaces prod.py on a server.
"""

from sanaa_common.jwt_keys import verifying_key_from_file
from sanaa_common.testing import TEST_PUBLIC_KEY

from .base import *  # noqa: F403
from .base import JWT_PUBLIC_KEY_FILE, SIMPLE_JWT

DEBUG = True
SIMPLE_JWT = {
    **SIMPLE_JWT,
    "VERIFYING_KEY": (
        verifying_key_from_file(JWT_PUBLIC_KEY_FILE) if JWT_PUBLIC_KEY_FILE else TEST_PUBLIC_KEY
    ),
}
