from django.urls import path

from . import apis

urlpatterns = [
    path("photos/post/<str:token>", apis.PostPhotoFileApi.as_view(), name="post-photo"),
    path("trades", apis.TradesApi.as_view(), name="trades"),
    path("workers", apis.WorkerSearchApi.as_view(), name="worker-search"),
    path("workers/me/profile", apis.WorkerProfileApi.as_view(), name="worker-profile"),
    path("workers/me/posts", apis.WorkerPostApi.as_view(), name="worker-posts"),
    path("staff/posts", apis.StaffPostApi.as_view(), name="staff-posts"),
    path(
        "staff/posts/<int:post_id>/approve",
        apis.ApprovePostApi.as_view(),
        name="staff-post-approve",
    ),
    path(
        "staff/posts/<int:post_id>/reject",
        apis.RejectPostApi.as_view(),
        name="staff-post-reject",
    ),
    path(
        "workers/<int:worker_id>",
        apis.PublicWorkerProfileApi.as_view(),
        name="public-worker-profile",
    ),
    path(
        "workers/<int:worker_id>/posts",
        apis.PublicPostsApi.as_view(),
        name="public-worker-posts",
    ),
]
