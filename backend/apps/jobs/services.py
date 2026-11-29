from decimal import Decimal

from django.db import transaction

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
