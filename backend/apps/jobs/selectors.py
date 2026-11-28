from django.db.models import QuerySet

from .models import Application, JobRequest


def list_requests_for_client(*, client_user_id: int) -> QuerySet[JobRequest]:
    """The requests created by one client, newest first, with their photos (one extra query)."""
    return (
        JobRequest.objects.filter(client_user_id=client_user_id)
        .prefetch_related("photos")
        .order_by("-created_at", "-id")
    )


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
