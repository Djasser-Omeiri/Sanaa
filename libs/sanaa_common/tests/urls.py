"""Small views that use the library, only for its tests."""

from django.urls import path
from rest_framework.response import Response
from rest_framework.views import APIView

from sanaa_common import exceptions
from sanaa_common.calls import call_service
from sanaa_common.health import HealthApi
from sanaa_common.internal import InternalOnly
from sanaa_common.permissions import IsWorker, token_roles

ERRORS = {
    "bad": exceptions.ApplicationError,
    "forbidden": exceptions.Forbidden,
    "missing": exceptions.NotFound,
    "conflict": exceptions.Conflict,
    "unavailable": exceptions.ServiceUnavailable,
}


class WhoAmIApi(APIView):
    def get(self, request):
        return Response({"user_id": request.user.id, "roles": token_roles(request)})


class WorkerOnlyApi(APIView):
    permission_classes = [IsWorker]

    def get(self, request):
        return Response({"ok": True})


class InternalApi(APIView):
    authentication_classes = []
    permission_classes = [InternalOnly]

    def get(self, request):
        return Response({"ok": True})


class RaiseApi(APIView):
    authentication_classes = []
    permission_classes = []

    def get(self, request, kind):
        raise ERRORS[kind](f"{kind} happened")


class CallWorkersApi(APIView):
    authentication_classes = []
    permission_classes = []

    def get(self, request):
        return Response({"answer": call_service("workers", "/internal/thing", {"id": 1})})


urlpatterns = [
    path("health", HealthApi.as_view()),
    path("whoami", WhoAmIApi.as_view()),
    path("worker-only", WorkerOnlyApi.as_view()),
    path("internal/thing", InternalApi.as_view()),
    path("raise/<str:kind>", RaiseApi.as_view()),
    path("call-workers", CallWorkersApi.as_view()),
]
