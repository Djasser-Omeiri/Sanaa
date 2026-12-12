from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from sanaa_common.health import HealthApi

# There is no /media/ route: the request photos are served only by the photo view of jobs
# (see sanaa_common/photo_urls.py); the portfolio photos are in the workers service (M3.2).
urlpatterns = [
    # accounts (auth/*, me) moved to the auth service in M3.1, workers (trades, workers/*,
    # staff/posts, photos/post) to the workers service in M3.2.
    path("api/v1/", include("apps.jobs.urls")),
    path("api/v1/", include("apps.reviews.urls")),
    # /health for Consul (M1.1). The monolith has no /internal/ endpoint since M3.2.
    path("health", HealthApi.as_view(), name="health"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema")),
]
