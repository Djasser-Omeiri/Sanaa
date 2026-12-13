from django.urls import path

from . import apis

urlpatterns = [
    path("photos/request/<str:token>", apis.RequestPhotoFileApi.as_view(), name="request-photo"),
    path("applications/mine", apis.MyApplicationListApi.as_view(), name="application-mine"),
    path("requests", apis.CreateRequestApi.as_view(), name="request-create"),
    path("requests/mine", apis.MyRequestListApi.as_view(), name="request-mine"),
    path("requests/nearby", apis.NearbyRequestListApi.as_view(), name="request-nearby"),
    path("requests/<int:request_id>", apis.RequestDetailApi.as_view(), name="request-detail"),
    path("requests/<int:request_id>/apply", apis.ApplyApi.as_view(), name="request-apply"),
    path(
        "requests/<int:request_id>/applications",
        apis.ApplicantListApi.as_view(),
        name="request-applicants",
    ),
    path(
        "requests/<int:request_id>/confirm/<int:application_id>",
        apis.ConfirmWorkerApi.as_view(),
        name="request-confirm",
    ),
    path(
        "requests/<int:request_id>/complete",
        apis.CompleteRequestApi.as_view(),
        name="request-complete",
    ),
    # request moderation (staff)
    path("staff/requests", apis.StaffRequestListApi.as_view(), name="staff-requests"),
    path(
        "staff/requests/<int:request_id>/approve",
        apis.ApproveRequestApi.as_view(),
        name="staff-request-approve",
    ),
    path(
        "staff/requests/<int:request_id>/reject",
        apis.RejectRequestApi.as_view(),
        name="staff-request-reject",
    ),
]
