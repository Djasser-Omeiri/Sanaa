from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

# There is no /media/ route: uploaded photos are served only by the photo views of the
# workers and jobs apps (see common/photo_urls.py).
urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("apps.accounts.urls")),
    path("api/v1/", include("apps.workers.urls")),
    path("api/v1/", include("apps.jobs.urls")),
    path("api/v1/", include("apps.reviews.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema")),
]
