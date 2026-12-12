"""The user a service builds from a token alone (M3.1), without any users table.

The auth service signs the tokens; workers, jobs and notifications only verify them with
JWTStatelessUserAuthentication. SimpleJWT writes the user id in the token as text ("7"), and
its TokenUser gives it back as text, so request.user.id == application.worker_user_id would be
False everywhere. This TokenUser turns the id back into the number the services store.

In the settings of every service that only verifies tokens:

    SIMPLE_JWT = {..., "TOKEN_USER_CLASS": "sanaa_common.authentication.TokenUser"}
"""

from functools import cached_property

from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.models import TokenUser as SimpleJWTTokenUser
from rest_framework_simplejwt.settings import api_settings


class TokenUser(SimpleJWTTokenUser):
    @cached_property
    def id(self) -> int:
        raw = self.token[api_settings.USER_ID_CLAIM]
        try:
            return int(raw)
        except (TypeError, ValueError):
            raise AuthenticationFailed("The token has no valid user id.") from None

    @cached_property
    def pk(self) -> int:
        return self.id
