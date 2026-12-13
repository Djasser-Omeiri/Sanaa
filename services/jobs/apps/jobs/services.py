from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import NamedTuple

from django.db import transaction
from django.utils import timezone
from sanaa_common.exceptions import ApplicationError, Conflict, Forbidden, NotFound
from sanaa_common.images import strip_metadata

# clients is the only door to accounts and workers (M1.3); events announces what happened.
from . import clients, events, selectors
from .clients import PortfolioPost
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
    """A client publishes a job request (FP2). It starts "open" and "pending": workers only see
    it once the staff approve it (request moderation)."""
    if trade_id not in clients.existing_trade_ids(trade_ids=[trade_id]):
        raise NotFound("Trade not found.")
    if len(photos) > MAX_PHOTOS:
        raise ApplicationError(f"A request accepts at most {MAX_PHOTOS} photos.")
    clean_photos = [strip_metadata(image) for image in photos]  # a bad photo stops everything here

    job_request = JobRequest.objects.create(
        client_user_id=client_user_id,
        trade_id=trade_id,
        description=description.strip(),
        latitude=latitude,
        longitude=longitude,
        general_area=general_area.strip(),
        status=JobRequest.Status.OPEN,
        moderation_status=JobRequest.ModerationStatus.PENDING,
    )
    for image in clean_photos:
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
      only, never the exact location. Photos only while the request is open. Only once the
      staff approved it (request moderation).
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

    is_approved = job_request.moderation_status == JobRequest.ModerationStatus.APPROVED
    if "worker" in roles and is_approved:
        is_open = job_request.status == JobRequest.Status.OPEN
        my_application = selectors.get_application(request_id=request_id, worker_user_id=user_id)
        can_apply = is_open and clients.can_apply_to_trade(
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
    user = clients.get_user(user_id=application.worker_user_id)
    if user is None:
        raise NotFound("User not found.")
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
    if job_request.moderation_status != JobRequest.ModerationStatus.APPROVED:
        raise Conflict("This request is not open for applications yet.")
    if job_request.status != JobRequest.Status.OPEN:
        raise Conflict("This request is no longer open.")
    # False when the worker has no profile yet, or the profile lacks the request's trade.
    if not clients.can_apply_to_trade(user_id=worker_user_id, trade_id=job_request.trade_id):
        raise Forbidden("Your worker profile does not include the trade of this request.")
    if selectors.application_exists(request_id=request_id, worker_user_id=worker_user_id):
        raise Conflict("You already applied to this request.")
    application = Application.objects.create(request=job_request, worker_user_id=worker_user_id)
    events.publish_on_commit(
        events.APPLICATION_CREATED,
        {
            "request_id": job_request.id,
            "client_user_id": job_request.client_user_id,
            "worker_user_id": worker_user_id,
        },
    )
    return application


def list_nearby_requests_for_worker(
    *, worker_user_id: int, radius_km: int | None = None
) -> list[JobRequest]:
    """The open requests a worker can see: their trades, inside their search radius (FP6).

    radius_km replaces the radius saved on the worker profile for this one search.
    """
    # Trades, base location and radius come from the workers module (task B1.1).
    search_area = clients.get_search_area(user_id=worker_user_id)
    if search_area is None:
        raise NotFound("Create your worker profile first.")
    return selectors.list_nearby_requests(
        trade_ids=list(search_area["trade_ids"]),
        latitude=float(search_area["latitude"]),
        longitude=float(search_area["longitude"]),
        radius_km=radius_km or search_area["radius_km"],
    )


# ---------------------------------------------------------------------------------------------
# C2.3: the applicants of a request, for the client who owns it (FP8)
# The data comes from three modules (jobs, accounts, workers), through clients (M1.3): one call
# for all the users and one for all the profiles, whatever the number of applicants.
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Applicant:
    application_id: int
    status: str
    applied_at: datetime
    worker_user_id: int
    full_name: str
    phone: str | None  # visible here only because the caller owns the request (FP8)
    bio: str
    trades: list[str]
    portfolio: list[PortfolioPost]  # approved posts only
    # From the worker profile (task B3.1). score is the average rating from 1 to 5, or None
    # while the worker has no review yet (a 0 would look like a bad rating).
    score: float | None = None
    review_count: int = 0


def list_applicants(*, request_id: int, client_user_id: int) -> list[Applicant]:
    """The workers who applied to a request, with their portfolio and phone number (FP8).

    Only the client who owns the request may see them.
    """
    job_request = selectors.get_request(request_id=request_id)
    if job_request is None:
        raise NotFound("Job request not found.")
    if job_request.client_user_id != client_user_id:
        raise Forbidden("Only the client who created this request can see its applicants.")

    applications = list(selectors.list_applications_for_request(request_id=request_id))
    worker_ids = [application.worker_user_id for application in applications]
    users = clients.get_users(user_ids=worker_ids)
    profiles = clients.get_profiles(user_ids=worker_ids)

    applicants = []
    for application in applications:
        user = users.get(application.worker_user_id)
        if user is None:
            raise NotFound("User not found.")
        profile = profiles.get(application.worker_user_id)  # None: no worker profile yet
        applicants.append(
            Applicant(
                application_id=application.id,
                status=application.status,
                applied_at=application.created_at,
                worker_user_id=application.worker_user_id,
                full_name=user.full_name,
                phone=user.phone,
                bio=profile.bio if profile else "",
                trades=profile.trades if profile else [],
                portfolio=profile.portfolio if profile else [],
                score=profile.score if profile else None,
                review_count=profile.review_count if profile else 0,
            )
        )
    return applicants


# ---------------------------------------------------------------------------------------------
# C3.1: the client confirms one worker (FP9)
# ---------------------------------------------------------------------------------------------


@transaction.atomic  # all the changes below are saved together, or none of them
def confirm_worker(*, request_id: int, application_id: int, client_user_id: int) -> Application:
    """The client who owns an open request chooses one applicant.

    The chosen application becomes "confirmed", every other application of the request becomes
    "not_selected", and the request becomes "worker_confirmed" (so nobody can apply any more).
    """
    # Lock the request first: an apply (C2.1) or a second confirm on the same request waits
    # until this transaction ends, then sees the new status.
    job_request = selectors.get_request(request_id=request_id, for_update=True)
    if job_request is None:
        raise NotFound("Job request not found.")
    if job_request.client_user_id != client_user_id:
        raise Forbidden("Only the client who created this request can confirm a worker.")
    if job_request.status != JobRequest.Status.OPEN:
        raise Conflict("A worker is already confirmed for this request.")

    application = selectors.get_application_of_request(
        request_id=request_id, application_id=application_id
    )
    if application is None:
        raise NotFound("Application not found for this request.")

    application.status = Application.Status.CONFIRMED
    application.save(update_fields=["status", "updated_at"])
    others = job_request.applications.exclude(id=application.id)
    not_selected_ids = list(others.values_list("worker_user_id", flat=True))
    # .update() writes all the other applications in one query (it does not call save(),
    # so updated_at is set here by hand).
    others.update(status=Application.Status.NOT_SELECTED, updated_at=timezone.now())
    job_request.status = JobRequest.Status.WORKER_CONFIRMED
    job_request.confirmed_at = timezone.now()
    job_request.save(update_fields=["status", "confirmed_at", "updated_at"])

    events.publish_on_commit(
        events.APPLICATION_CONFIRMED,
        {
            "request_id": job_request.id,
            "client_user_id": job_request.client_user_id,
            "worker_user_id": application.worker_user_id,
        },
    )
    for worker_user_id in not_selected_ids:
        events.publish_on_commit(
            events.APPLICATION_NOT_SELECTED,
            {"request_id": job_request.id, "worker_user_id": worker_user_id},
        )
    return application


# ---------------------------------------------------------------------------------------------
# C3.3: the client marks the job as done (FP10, added by the team lead, not in the UML)
# Status flow: open -> worker_confirmed (C3.1) -> completed (here). Only a completed request
# can be reviewed (task B3.3).
# ---------------------------------------------------------------------------------------------


@transaction.atomic
def complete_request(*, request_id: int, client_user_id: int) -> JobRequest:
    """The client who owns the request says the confirmed worker has done the job."""
    job_request = selectors.get_request(request_id=request_id, for_update=True)
    if job_request is None:
        raise NotFound("Job request not found.")
    if job_request.client_user_id != client_user_id:
        raise Forbidden("Only the client who created this request can mark it as completed.")
    if job_request.status == JobRequest.Status.COMPLETED:
        raise Conflict("This request is already completed.")
    if job_request.status != JobRequest.Status.WORKER_CONFIRMED:
        raise Conflict("Confirm a worker before marking the job as completed.")

    job_request.status = JobRequest.Status.COMPLETED
    job_request.completed_at = timezone.now()
    job_request.save(update_fields=["status", "completed_at", "updated_at"])

    confirmed = selectors.get_confirmed_application(request_id=request_id)
    events.publish_on_commit(
        events.REQUEST_COMPLETED,
        {
            "request_id": job_request.id,
            "client_user_id": job_request.client_user_id,
            "worker_user_id": confirmed.worker_user_id,
        },
    )
    return job_request


# ---------------------------------------------------------------------------------------------
# Request moderation: staff approve client requests before workers can see them. A rejected
# (or still pending) request can be edited by its owner, which sends it back to the staff.
# ---------------------------------------------------------------------------------------------

STAFF_ROLE = "staff"
EDITABLE_MODERATION = (JobRequest.ModerationStatus.PENDING, JobRequest.ModerationStatus.REJECTED)


@transaction.atomic
def update_request(
    *,
    request_id: int,
    client_user_id: int,
    trade_id: int,
    description: str,
    latitude: Decimal,
    longitude: Decimal,
    general_area: str,
    photos=(),
    keep_photo_ids=(),
) -> JobRequest:
    """The owner changes a request that is pending or was rejected; it goes back to "pending".

    keep_photo_ids are the existing photos to keep: the other photos are removed, and the new
    photos are added after them (0 to 3 photos in total, FP2). An approved request cannot be
    changed any more: workers may already have applied to it.
    """
    job_request = selectors.get_request(request_id=request_id, for_update=True)
    if job_request is None:
        raise NotFound("Job request not found.")
    if job_request.client_user_id != client_user_id:
        raise Forbidden("Only the client who created this request can change it.")
    if job_request.moderation_status not in EDITABLE_MODERATION:
        raise Conflict("Only a pending or rejected request can be changed.")
    if trade_id not in clients.existing_trade_ids(trade_ids=[trade_id]):
        raise NotFound("Trade not found.")

    current = {photo.id: photo for photo in job_request.photos.all()}
    keep = set(keep_photo_ids)
    if not keep <= current.keys():
        raise ApplicationError("A photo to keep does not belong to this request.")
    if len(keep) + len(photos) > MAX_PHOTOS:
        raise ApplicationError(f"A request accepts at most {MAX_PHOTOS} photos.")
    clean_photos = [strip_metadata(image) for image in photos]  # a bad photo stops everything here

    removed = [photo for photo_id, photo in current.items() if photo_id not in keep]
    for photo in removed:
        photo.delete()
    # The files go once the change is saved: a photo may have been rejected for what it shows.
    files = [photo.image for photo in removed]
    transaction.on_commit(lambda: [image.delete(save=False) for image in files])
    for image in clean_photos:
        RequestPhoto.objects.create(request=job_request, image=image)

    job_request.trade_id = trade_id
    job_request.description = description.strip()
    job_request.latitude = latitude
    job_request.longitude = longitude
    job_request.general_area = general_area.strip()
    job_request.moderation_status = JobRequest.ModerationStatus.PENDING
    job_request.rejection_reason = ""
    job_request.reviewed_at = None
    job_request.reviewed_by_user_id = None
    job_request.save()
    return job_request


# The roles come from the caller's token (request.auth["roles"]), so jobs does not ask
# accounts (M1.3, as M1.2 does for workers).
def _ensure_staff(*, roles: Collection[str]) -> None:
    if STAFF_ROLE not in roles:
        raise Forbidden("Only staff can review job requests.")


def _get_request_for_review(*, request_id: int) -> JobRequest:
    job_request = selectors.get_request(request_id=request_id, for_update=True)
    if job_request is None:
        raise NotFound("Job request not found.")
    if job_request.moderation_status != JobRequest.ModerationStatus.PENDING:
        raise Conflict("Only pending requests can be reviewed.")
    return job_request


def _decide(job_request: JobRequest, *, status: str, reason: str, staff_user_id: int) -> JobRequest:
    job_request.moderation_status = status
    job_request.rejection_reason = reason
    job_request.reviewed_at = timezone.now()
    job_request.reviewed_by_user_id = staff_user_id
    job_request.save(
        update_fields=[
            "moderation_status",
            "rejection_reason",
            "reviewed_at",
            "reviewed_by_user_id",
            "updated_at",
        ]
    )
    return job_request


@transaction.atomic
def approve_request(*, request_id: int, staff_user_id: int, roles: Collection[str]) -> JobRequest:
    """Staff approve a pending request: workers of its trade nearby can now see it and apply."""
    _ensure_staff(roles=roles)
    job_request = _get_request_for_review(request_id=request_id)
    return _decide(
        job_request,
        status=JobRequest.ModerationStatus.APPROVED,
        reason="",
        staff_user_id=staff_user_id,
    )


@transaction.atomic
def reject_request(
    *, request_id: int, staff_user_id: int, rejection_reason: str, roles: Collection[str]
) -> JobRequest:
    """Staff reject a pending request with a reason; the client sees it and can edit the request."""
    _ensure_staff(roles=roles)
    reason = rejection_reason.strip()
    if not reason:
        raise ApplicationError("A rejection reason is required.")
    job_request = _get_request_for_review(request_id=request_id)
    return _decide(
        job_request,
        status=JobRequest.ModerationStatus.REJECTED,
        reason=reason,
        staff_user_id=staff_user_id,
    )


def list_requests_for_staff(*, status: str):
    """The moderation queue (pending) or the decided requests (approved, rejected)."""
    return selectors.list_requests_for_staff(status=status)


# ---------------------------------------------------------------------------------------------
# M3.8: the client deletes their own request while nobody has applied
# ---------------------------------------------------------------------------------------------


@transaction.atomic
def delete_request(*, request_id: int, client_user_id: int) -> None:
    """Delete a request of this client, with its photos, while nobody has applied to it.

    Another client's request answers 404, as if it did not exist (no hint that it does). A
    request with an application, or with a confirmed worker, gives 409: no worker loses a job
    they applied to, so no event is needed. The request row is locked first, so a worker who
    applies at the same moment either comes first (409 here) or finds no request (404).
    """
    job_request = selectors.get_request(request_id=request_id, for_update=True)
    if job_request is None or job_request.client_user_id != client_user_id:
        raise NotFound("Job request not found.")
    if job_request.applications.exists():
        raise Conflict(
            "This request has applications and cannot be deleted. Workers applied to it."
        )

    # The files go only once the deletion is saved: if anything fails, the photos stay.
    files = [photo.image for photo in job_request.photos.all()]
    job_request.delete()  # its photos are deleted with it (ForeignKey CASCADE)
    transaction.on_commit(lambda: [image.delete(save=False) for image in files])
