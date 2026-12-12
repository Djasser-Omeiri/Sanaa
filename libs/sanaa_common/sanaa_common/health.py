"""GET /health (M1.1): the check that Consul calls, so it needs no token."""

import logging

from django.db import DatabaseError, connection
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

logger = logging.getLogger(__name__)


def database_is_up() -> bool:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        logger.exception("Health check: the database does not answer.")
        return False
    return True


@extend_schema(exclude=True)
class HealthApi(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        if database_is_up():
            return Response({"status": "ok"})
        return Response(
            {"message": "The database does not answer."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
