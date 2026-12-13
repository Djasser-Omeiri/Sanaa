from django.db.models import QuerySet
from sanaa_common.geo import bounding_box, haversine_km

from .models import Application, JobRequest, RequestPhoto


def list_requests_for_client(*, client_user_id: int) -> QuerySet[JobRequest]:
    """The requests created by one client, newest first, with their photos (one extra query)."""
    return (
        JobRequest.objects.filter(client_user_id=client_user_id)
        .prefetch_related("photos")
        .order_by("-created_at", "-id")
    )


def get_request_with_photos(*, request_id: int) -> JobRequest | None:
    return JobRequest.objects.filter(id=request_id).prefetch_related("photos").first()


def list_requests_for_staff(*, status: str) -> QuerySet[JobRequest]:
    """Requests by moderation status, with their photos (request moderation).

    Pending: the one waiting the longest first (updated_at changes when a client resends an
    edited request). Approved and rejected: the latest decision first.
    """
    queryset = JobRequest.objects.filter(moderation_status=status).prefetch_related("photos")
    if status == JobRequest.ModerationStatus.PENDING:
        return queryset.order_by("updated_at", "id")
    return queryset.order_by("-reviewed_at", "-id")


def get_request_photo(*, photo_id: int) -> RequestPhoto | None:
    return RequestPhoto.objects.filter(id=photo_id).first()


def get_application(*, request_id: int, worker_user_id: int) -> Application | None:
    return Application.objects.filter(request_id=request_id, worker_user_id=worker_user_id).first()


def get_confirmed_application(*, request_id: int) -> Application | None:
    """The application the client confirmed (task C3.1), or None. There is at most one."""
    return Application.objects.filter(
        request_id=request_id, status=Application.Status.CONFIRMED
    ).first()


def get_request(*, request_id: int, for_update: bool = False) -> JobRequest | None:
    """One request, or None. for_update=True locks the row until the transaction ends, so two
    actions on the same request (two applies, apply and confirm...) cannot run at the same time.
    """
    queryset = JobRequest.objects.filter(id=request_id)
    if for_update:
        queryset = queryset.select_for_update()
    return queryset.first()


def application_exists(*, request_id: int, worker_user_id: int) -> bool:
    return Application.objects.filter(request_id=request_id, worker_user_id=worker_user_id).exists()


def list_applications_for_worker(*, worker_user_id: int) -> QuerySet[Application]:
    """A worker's own applications, newest first, with their request (one query, a JOIN)."""
    return (
        Application.objects.filter(worker_user_id=worker_user_id)
        .select_related("request")
        .order_by("-created_at", "-id")
    )


def list_nearby_requests(
    *, trade_ids: list[int], latitude: float, longitude: float, radius_km: float
) -> list[JobRequest]:
    """Open, approved requests of these trades within radius_km of a point, closest first (FP6).

    Reads only this module's table and takes plain values, so it does not depend on the
    workers module (architecture document, section 6, pattern B).
    """
    # 1. Cheap filter in the database: status, trades and a square around the circle
    #    (uses the jobreq_nearby_idx index).
    lat_min, lat_max, lng_min, lng_max = bounding_box(latitude, longitude, radius_km)
    candidates = JobRequest.objects.filter(
        status=JobRequest.Status.OPEN,
        moderation_status=JobRequest.ModerationStatus.APPROVED,  # request moderation
        trade_id__in=trade_ids,
        latitude__range=(lat_min, lat_max),
        longitude__range=(lng_min, lng_max),
    )
    # 2. Exact distance in Python: keep the requests inside the circle, closest first.
    found = []
    for job_request in candidates:
        distance = haversine_km(
            latitude, longitude, float(job_request.latitude), float(job_request.longitude)
        )
        if distance <= radius_km:
            found.append((distance, job_request.id, job_request))
    found.sort(key=lambda item: (item[0], item[1]))  # by distance, then by id when equal
    return [job_request for _, _, job_request in found]


def list_applications_for_request(*, request_id: int) -> QuerySet[Application]:
    """All the applications of one request, first applied first."""
    return Application.objects.filter(request_id=request_id).order_by("created_at", "id")


def get_application_of_request(*, request_id: int, application_id: int) -> Application | None:
    """One application, only if it belongs to this request."""
    return Application.objects.filter(id=application_id, request_id=request_id).first()


def get_confirmed_worker(*, request_id: int) -> int | None:
    """The user id of the confirmed worker of a request, or None.

    Listed in the architecture document (section 8) as a function other modules may call:
    the reviews module (task B3.3) needs it to know which worker a review is about.
    Returns a plain id, never a model object.
    """
    return (
        Application.objects.filter(request_id=request_id, status=Application.Status.CONFIRMED)
        .values_list("worker_user_id", flat=True)
        .first()
    )
