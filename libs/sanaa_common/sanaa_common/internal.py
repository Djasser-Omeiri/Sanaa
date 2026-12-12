"""The door for calls between services (M1.1).

An internal view has no user token: it sets ``authentication_classes = []`` and
``permission_classes = [InternalOnly]``. Only a caller that sends the shared secret in the
``X-Service-Token`` header gets in.
"""

import hmac

from django.conf import settings
from rest_framework.permissions import BasePermission

from sanaa_common.exceptions import ApplicationError

HEADER = "X-Service-Token"


class InternalOnly(BasePermission):
    """Only another service that knows the shared token may call this view."""

    message = "This endpoint is only for other SANAA services."

    def has_permission(self, request, view):
        expected = getattr(settings, "INTERNAL_SERVICE_TOKEN", "") or ""
        if not expected:
            # No token configured: refuse everything. Without this check an empty header
            # would match an empty setting and open the door.
            return False
        sent = request.headers.get(HEADER, "")
        # Compare bytes: compare_digest refuses str with non-ASCII characters.
        return hmac.compare_digest(sent.encode(), expected.encode())


_MAX_ID = 2**63 - 1  # the biggest value of an id column (bigint)


def parse_id(raw: str | None, *, name: str) -> int:
    """One positive id from a query parameter, or 400 {"message": ...}."""
    message = f"{name} must be a positive integer."
    try:
        value = int(raw or "")
    except ValueError:
        raise ApplicationError(message) from None
    if not 1 <= value <= _MAX_ID:
        raise ApplicationError(message)  # a bigger number would crash the database query
    return value


def parse_ids(raw: str | None, *, name: str = "ids") -> list[int]:
    """A comma-separated list of positive ids ("1,2,3"), or 400 {"message": ...}. Empty gives []."""
    message = f"{name} must be a comma-separated list of positive integers."
    try:
        ids = [int(part) for part in (raw or "").split(",") if part.strip()]
    except ValueError:
        raise ApplicationError(message) from None
    if any(not 1 <= value <= _MAX_ID for value in ids):
        raise ApplicationError(message)
    return ids
