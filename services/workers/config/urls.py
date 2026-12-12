"""URLs of the workers service (M3.2).

Traefik sends here /api/v1/trades, /api/v1/workers/... (except /api/v1/workers/{id}/reviews,
which stays with the reviews), /api/v1/staff/posts/... and /api/v1/photos/post/... (section 5).
/internal/ is for the other services only and is never routed by Traefik.
"""

from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from sanaa_common.health import HealthApi

from apps.workers.urls import internal_urlpatterns as workers_internal

urlpatterns = [
    path("api/v1/", include("apps.workers.urls")),
    path("health", HealthApi.as_view(), name="health"),
    path("internal/", include(workers_internal)),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema")),
]
