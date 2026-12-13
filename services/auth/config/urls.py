"""URLs of the auth service (M3.1): accounts, the internal users endpoint and /health.

Traefik sends /api/v1/auth/* and /api/v1/me here; /internal/ is for the other services only
and is never routed by Traefik.
"""

from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from sanaa_common.health import HealthApi

from apps.accounts.urls import internal_urlpatterns as accounts_internal

urlpatterns = [
    path("api/v1/", include("apps.accounts.urls")),
    path("health", HealthApi.as_view(), name="health"),
    path("internal/", include(accounts_internal)),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema")),
]
