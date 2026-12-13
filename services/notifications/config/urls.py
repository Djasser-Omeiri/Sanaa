"""URLs of the notifications service (M4.2).

The notification endpoints arrive in M4.3. For now the service exposes its health check and
the API schema, like the other services.
"""

from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from sanaa_common.health import HealthApi

urlpatterns = [
    path("health", HealthApi.as_view(), name="health"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema")),
]
