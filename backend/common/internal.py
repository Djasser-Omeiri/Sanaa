"""The door for calls between services (M1.1).

An internal view has no user token: it sets ``authentication_classes = []`` and
``permission_classes = [InternalOnly]``. Only a caller that sends the shared secret in the
``X-Service-Token`` header gets in.
"""

import hmac

from django.conf import settings
from rest_framework.permissions import BasePermission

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
