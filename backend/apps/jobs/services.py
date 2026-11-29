from decimal import Decimal
from typing import NamedTuple

from django.db import transaction

from apps.accounts import selectors as account_selectors  # allowed: accounts comes before jobs
from apps.workers import selectors as worker_selectors  # allowed: workers comes before jobs
from common.exceptions import ApplicationError, Conflict, Forbidden, NotFound

from . import selectors
from .models import Application, JobRequest, RequestPhoto

MAX_PHOTOS = 3  # a request has 0 to 3 photos (FP2)


@transaction.atomic  # the request and its photos are saved together, or not at all
def create_request(
    *,
    client_user_id: int,
    trade_id: int,
    description: str,
    latitude: Decimal,
    longitude: Decimal,
    general_area: str,
    photos=(),
) -> JobRequest:
    """A client publishes a job request (FP2). It starts with the status "open"."""
    if trade_id not in worker_selectors.existing_trade_ids(trade_ids=[trade_id]):
        raise NotFound("Trade not found.")
    if len(photos) > MAX_PHOTOS:
        raise ApplicationError(f"A request accepts at most {MAX_PHOTOS} photos.")

    job_request = JobRequest.objects.create(
        client_user_id=client_user_id,
        trade_id=trade_id,
        description=description.strip(),
        latitude=latitude,
        longitude=longitude,
        general_area=general_area.strip(),
        status=JobRequest.Status.OPEN,
    )
    for image in photos:
        RequestPhoto.objects.create(request=job_request, image=image)
    return job_request


# ---------------------------------------------------------------------------------------------
# C2.5: one request, seen differently by its owner and by a worker (FP2, FP6, FC2)
# ---------------------------------------------------------------------------------------------

OWNER_VIEW = "owner"
WORKER_VIEW = "worker"


class ConfirmedWorker(NamedTuple):
    worker_user_id: int
    full_name: str
    phone: str | None


class RequestDetail(NamedTuple):
    view: str  # OWNER_VIEW or WORKER_VIEW: decides which fields the API shows
    request: JobRequest
    show_photos: bool
    confirmed_worker: ConfirmedWorker | None = None  # owner view only
    my_application: Application | None = None  # worker view only


def get_request_detail(*, request_id: int, user_id: int, roles: list[str]) -> RequestDetail:
    """Who may see a request, and how much of it.

    - The client who created it: everything, with the confirmed worker and their phone.
    - A worker who applied to it, or who has its trade while it is open: the general area
      only, never the exact location. Photos only while the request is open.
    - Anyone else: Forbidden.
    """
    job_request = selectors.get_request_with_photos(request_id=request_id)
    if job_request is None:
        raise NotFound("Job request not found.")

    if job_request.client_user_id == user_id:
        return RequestDetail(
            view=OWNER_VIEW,
            request=job_request,
            show_photos=True,
            confirmed_worker=_confirmed_worker(request_id=request_id),
        )

    if "worker" in roles:
        is_open = job_request.status == JobRequest.Status.OPEN
        my_application = selectors.get_application(request_id=request_id, worker_user_id=user_id)
        can_apply = is_open and worker_selectors.can_apply_to_trade(
            user_id=user_id, trade_id=job_request.trade_id
        )
        if my_application is not None or can_apply:
            return RequestDetail(
                view=WORKER_VIEW,
                request=job_request,
                show_photos=is_open,
                my_application=my_application,
            )

    raise Forbidden("You cannot see this request.")


def _confirmed_worker(*, request_id: int) -> ConfirmedWorker | None:
    application = selectors.get_confirmed_application(request_id=request_id)
    if application is None:
        return None
    user = account_selectors.get_user(user_id=application.worker_user_id)
    return ConfirmedWorker(
        worker_user_id=application.worker_user_id, full_name=user.full_name, phone=user.phone
    )


@transaction.atomic  # needed: the lock taken by for_update lasts until the end of the transaction
def apply_to_request(*, request_id: int, worker_user_id: int) -> Application:
    """A worker applies to an open job request of one of their trades (FP7)."""
    # Lock the request first, so this apply and a confirm (task C3.1) cannot run together.
    job_request = selectors.get_request(request_id=request_id, for_update=True)
    if job_request is None:
        raise NotFound("Job request not found.")
    if job_request.status != JobRequest.Status.OPEN:
        raise Conflict("This request is no longer open.")
    # False when the worker has no profile yet, or the profile lacks the request's trade.
    if not worker_selectors.can_apply_to_trade(
        user_id=worker_user_id, trade_id=job_request.trade_id
    ):
        raise Forbidden("Your worker profile does not include the trade of this request.")
    if selectors.application_exists(request_id=request_id, worker_user_id=worker_user_id):
        raise Conflict("You already applied to this request.")
    return Application.objects.create(request=job_request, worker_user_id=worker_user_id)


def list_nearby_requests_for_worker(
    *, worker_user_id: int, radius_km: int | None = None
) -> list[JobRequest]:
    """The open requests a worker can see: their trades, inside their search radius (FP6).

    radius_km replaces the radius saved on the worker profile for this one search.
    """
    # Trades, base location and radius come from the workers module (task B1.1).
    search_area = worker_selectors.get_search_area(user_id=worker_user_id)
    if search_area is None:
        raise NotFound("Create your worker profile first.")
    return selectors.list_nearby_requests(
        trade_ids=list(search_area["trade_ids"]),
        latitude=float(search_area["latitude"]),
        longitude=float(search_area["longitude"]),
        radius_km=radius_km or search_area["radius_km"],
    )
