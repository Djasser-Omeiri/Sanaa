from django.db import transaction
from django.db.models import QuerySet
from sanaa_common.exceptions import ApplicationError, Conflict, Forbidden, NotFound

# Reviews moves into the jobs service (section 5): it reaches workers only through jobs.clients
# and announces a new review through jobs.events (M1.3).
from apps.jobs import clients as job_clients
from apps.jobs import events as job_events
from apps.jobs import selectors as job_selectors

from . import selectors
from .models import Review

MIN_RATING = 1
MAX_RATING = 5
COMPLETED_STATUS = "completed"


def _validate_rating(*, rating: int) -> None:
    if not MIN_RATING <= rating <= MAX_RATING:
        raise ApplicationError(f"Rating must be between {MIN_RATING} and {MAX_RATING}.")


@transaction.atomic
def create_review(
    *, request_id: int, client_user_id: int, rating: int, comment: str = ""
) -> Review:
    """The request owner reviews the confirmed worker after the job is completed (FP10)."""
    _validate_rating(rating=rating)
    job_request = job_selectors.get_request(request_id=request_id, for_update=True)
    if job_request is None:
        raise NotFound("Job request not found.")
    if job_request.client_user_id != client_user_id:
        raise Forbidden("Only the client who created this request can review it.")
    if job_request.status != COMPLETED_STATUS:
        raise Conflict("Only completed requests can be reviewed.")
    if selectors.review_exists_for_request(request_id=request_id):
        raise Conflict("This request already has a review.")

    worker_user_id = job_selectors.get_confirmed_worker(request_id=request_id)
    if worker_user_id is None:
        raise Conflict("This request has no confirmed worker.")

    review = Review.objects.create(
        request_id=request_id,
        client_user_id=job_request.client_user_id,
        worker_user_id=worker_user_id,
        rating=rating,
        comment=(comment or "").strip(),
    )
    # Temporary: the score is still updated here, in the same transaction (GP B3.3). M4.6 makes
    # workers update it from the review.created event, and M4.7 removes this call.
    job_clients.update_worker_score(user_id=worker_user_id, rating=rating)
    job_events.publish_on_commit(
        job_events.REVIEW_CREATED,
        {
            "review_id": review.id,
            "request_id": request_id,
            "worker_user_id": worker_user_id,
            "rating": rating,
        },
    )
    return review


def get_review_for_request(*, request_id: int, client_user_id: int) -> Review:
    """The review of one request, for the client who owns it (so the app knows it was rated)."""
    job_request = job_selectors.get_request(request_id=request_id)
    if job_request is None:
        raise NotFound("Job request not found.")
    if job_request.client_user_id != client_user_id:
        raise Forbidden("Only the client who created this request can see its review.")
    review = selectors.get_review_for_request(request_id=request_id)
    if review is None:
        raise NotFound("This request has no review yet.")
    return review


def list_reviews_for_worker(*, worker_id: int) -> QuerySet[Review]:
    """The reviews of one worker profile, newest first (FP11)."""
    worker_user_id = job_clients.get_user_id_for_profile(profile_id=worker_id)
    if worker_user_id is None:
        raise NotFound("Worker profile not found.")
    return selectors.list_reviews_for_worker(worker_user_id=worker_user_id)
