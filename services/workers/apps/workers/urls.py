from django.urls import path

from . import apis, internal

urlpatterns = [
    path("photos/post/<str:token>", apis.PostPhotoFileApi.as_view(), name="post-photo"),
    path("trades", apis.TradesApi.as_view(), name="trades"),
    path("workers", apis.WorkerSearchApi.as_view(), name="worker-search"),
    path("workers/me/profile", apis.WorkerProfileApi.as_view(), name="worker-profile"),
    path("workers/me/posts", apis.WorkerPostApi.as_view(), name="worker-posts"),
    path(
        "workers/me/posts/<int:post_id>",
        apis.WorkerPostDetailApi.as_view(),
        name="worker-post",
    ),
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

# Mounted under /internal/ by config/urls.py, outside /api/v1/ (M1.2, section 5).
internal_urlpatterns = [
    path("trades/exists", internal.TradesExistsApi.as_view(), name="internal-trades-exists"),
    path("workers/profiles", internal.ProfilesApi.as_view(), name="internal-worker-profiles"),
    path(
        "workers/profiles/<int:profile_id>/user",
        internal.ProfileUserApi.as_view(),
        name="internal-profile-user",
    ),
    path(
        "workers/<int:user_id>/can-apply",
        internal.CanApplyApi.as_view(),
        name="internal-can-apply",
    ),
    path(
        "workers/<int:user_id>/search-area",
        internal.SearchAreaApi.as_view(),
        name="internal-search-area",
    ),
    # Temporary (M3.2): deleted by M4.6, when the score comes from the review.created event.
    path(
        "workers/<int:user_id>/score-update",
        internal.ScoreUpdateApi.as_view(),
        name="internal-score-update",
    ),
]
