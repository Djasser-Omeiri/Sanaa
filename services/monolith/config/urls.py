from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from sanaa_common.health import HealthApi

from apps.workers.urls import internal_urlpatterns as workers_internal

# There is no /media/ route: uploaded photos are served only by the photo views of the
# workers and jobs apps (see sanaa_common/photo_urls.py).
urlpatterns = [
    # accounts (auth/*, me) moved to the auth service in M3.1.
    path("api/v1/", include("apps.workers.urls")),
    path("api/v1/", include("apps.jobs.urls")),
    path("api/v1/", include("apps.reviews.urls")),
    # Service endpoints (M1.1): /health for Consul, /internal/ for other services only.
    path("health", HealthApi.as_view(), name="health"),
    path("internal/", include(workers_internal)),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema")),
]
