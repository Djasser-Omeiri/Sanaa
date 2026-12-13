from django.urls import path

from . import apis

urlpatterns = [
    path(
        "requests/<int:request_id>/review",
        apis.CreateReviewApi.as_view(),
        name="request-review",
    ),
    path(
        "workers/<int:worker_id>/reviews",
        apis.WorkerReviewListApi.as_view(),
        name="worker-reviews",
    ),
]
