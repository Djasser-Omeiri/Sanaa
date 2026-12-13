from collections.abc import Collection, Iterable
from decimal import Decimal

from django.core.files.uploadedfile import UploadedFile
from django.db import IntegrityError, transaction
from django.utils import timezone
from sanaa_common.exceptions import ApplicationError, Conflict, Forbidden, NotFound
from sanaa_common.images import strip_metadata

from . import selectors
from .models import PortfolioPost, PostPhoto, WorkerProfile

WORKER_ROLE = "worker"
STAFF_ROLE = "staff"
MIN_RADIUS_KM = 1
MIN_PHOTOS = 3
MIN_RATING = 1
MAX_RATING = 5
MAX_TITLE_LENGTH = 120
MAX_DESCRIPTION_LENGTH = 2000


# The roles come from the caller's token (request.auth["roles"]), so workers does not
# ask accounts any more (M1.2). Refuse when the role is not in the list, even if it is empty.
def _ensure_worker(*, roles: Collection[str]) -> None:
    if WORKER_ROLE not in roles:
        raise Forbidden("Only workers can have a worker profile.")


def _ensure_staff(*, roles: Collection[str]) -> None:
    if STAFF_ROLE not in roles:
        raise Forbidden("Only staff can review portfolio posts.")


def _validate_location(*, latitude: Decimal, longitude: Decimal) -> None:
    if not (Decimal("-90") <= latitude <= Decimal("90")):
        raise ApplicationError("Latitude must be between -90 and 90.")
    if not (Decimal("-180") <= longitude <= Decimal("180")):
        raise ApplicationError("Longitude must be between -180 and 180.")


def _validate_radius(*, radius_km: int) -> None:
    if radius_km < MIN_RADIUS_KM:
        raise ApplicationError(f"Search radius must be at least {MIN_RADIUS_KM} km.")


def _validate_rating(*, rating: int) -> None:
    if not MIN_RATING <= rating <= MAX_RATING:
        raise ApplicationError(f"Rating must be between {MIN_RATING} and {MAX_RATING}.")


def _validate_trade_ids(*, trade_ids: Iterable[int]) -> tuple[int, ...]:
    ids = tuple(dict.fromkeys(trade_ids))
    if not ids:
        raise ApplicationError("Choose at least one trade.")
    missing = set(ids) - selectors.existing_trade_ids(trade_ids=ids)
    if missing:
        raise NotFound("Trade not found.")
    return ids


def _clean_text(*, value: str, name: str, max_length: int) -> str:
    value = value.strip()
    if not value:
        raise ApplicationError(f"{name} is required.")
    if len(value) > max_length:
        raise ApplicationError(f"{name} must be at most {max_length} characters.")
    return value


def _validate_photos(*, photos: Iterable[UploadedFile]) -> tuple[UploadedFile, ...]:
    values = tuple(photos)
    if len(values) < MIN_PHOTOS:
        raise ApplicationError(f"A portfolio post needs at least {MIN_PHOTOS} photos.")
    return values


def _get_profile_for_user(*, user_id: int) -> WorkerProfile:
    profile = selectors.get_profile(user_id=user_id)
    if profile is None:
        raise NotFound("Worker profile not found.")
    return profile


def _replace_photos(*, post: PortfolioPost, photos: Iterable[UploadedFile]) -> None:
    old_photos = list(post.photos.all())
    post.photos.all().delete()
    post.photos.bulk_create(
        [
            PostPhoto(post=post, image=strip_metadata(image), position=position)
            for position, image in enumerate(photos, start=1)
        ]
    )

    def delete_old_files() -> None:
        for photo in old_photos:
            photo.image.delete(save=False)

    transaction.on_commit(delete_old_files)


def _mark_post_pending(*, post: PortfolioPost) -> PortfolioPost:
    post.moderation_status = PortfolioPost.ModerationStatus.PENDING
    post.rejection_reason = ""
    post.reviewed_at = None
    post.reviewed_by_user_id = None
    post.save(
        update_fields=[
            "moderation_status",
            "rejection_reason",
            "reviewed_at",
            "reviewed_by_user_id",
            "updated_at",
        ]
    )
    return post


def _get_post_for_review(*, post_id: int) -> PortfolioPost:
    post = selectors.get_post(post_id=post_id, for_update=True)
    if post is None:
        raise NotFound("Portfolio post not found.")
    if post.moderation_status != PortfolioPost.ModerationStatus.PENDING:
        raise Conflict("Only pending posts can be reviewed.")
    return post


def _clean_rejection_reason(*, rejection_reason: str) -> str:
    reason = rejection_reason.strip()
    if not reason:
        raise ApplicationError("A rejection reason is required.")
    return reason


@transaction.atomic
def create_profile(
    *,
    user_id: int,
    roles: Collection[str],
    base_latitude: Decimal,
    base_longitude: Decimal,
    trade_ids: Iterable[int],
    bio: str = "",
    search_radius_km: int = 10,
) -> WorkerProfile:
    _ensure_worker(roles=roles)
    if selectors.get_profile(user_id=user_id) is not None:
        raise Conflict("Worker profile already exists.")

    _validate_location(latitude=base_latitude, longitude=base_longitude)
    _validate_radius(radius_km=search_radius_km)
    valid_trade_ids = _validate_trade_ids(trade_ids=trade_ids)

    try:
        with transaction.atomic():
            profile = WorkerProfile.objects.create(
                user_id=user_id,
                bio=bio,
                base_latitude=base_latitude,
                base_longitude=base_longitude,
                search_radius_km=search_radius_km,
            )
    except IntegrityError:
        raise Conflict("Worker profile already exists.") from None

    profile.trades.set(valid_trade_ids)
    return profile


@transaction.atomic
def update_profile(
    *,
    user_id: int,
    roles: Collection[str],
    bio: str | None = None,
    base_latitude: Decimal | None = None,
    base_longitude: Decimal | None = None,
    search_radius_km: int | None = None,
    trade_ids: Iterable[int] | None = None,
) -> WorkerProfile:
    _ensure_worker(roles=roles)
    profile = selectors.get_profile(user_id=user_id)
    if profile is None:
        raise NotFound("Worker profile not found.")

    fields = []
    latitude = profile.base_latitude if base_latitude is None else base_latitude
    longitude = profile.base_longitude if base_longitude is None else base_longitude
    if base_latitude is not None or base_longitude is not None:
        _validate_location(latitude=latitude, longitude=longitude)
        if base_latitude is not None:
            profile.base_latitude = base_latitude
            fields.append("base_latitude")
        if base_longitude is not None:
            profile.base_longitude = base_longitude
            fields.append("base_longitude")

    if bio is not None:
        profile.bio = bio
        fields.append("bio")

    if search_radius_km is not None:
        _validate_radius(radius_km=search_radius_km)
        profile.search_radius_km = search_radius_km
        fields.append("search_radius_km")

    if trade_ids is not None:
        profile.trades.set(_validate_trade_ids(trade_ids=trade_ids))

    if fields:
        fields.append("updated_at")
        profile.save(update_fields=fields)
    elif trade_ids is not None:
        profile.save(update_fields=["updated_at"])

    return profile


@transaction.atomic
def update_score(*, user_id: int, rating: int) -> WorkerProfile:
    """Add one rating to the worker score, weighted by the number of reviews (FP11)."""
    _validate_rating(rating=rating)
    profile = selectors.get_profile(user_id=user_id, for_update=True)
    if profile is None:
        raise NotFound("Worker profile not found.")

    profile.review_count += 1
    profile.score = (profile.score * (profile.review_count - 1) + rating) / profile.review_count
    profile.save(update_fields=["score", "review_count", "updated_at"])
    return profile


@transaction.atomic
def create_post(
    *,
    user_id: int,
    title: str,
    description: str,
    photos: Iterable[UploadedFile],
) -> PortfolioPost:
    profile = _get_profile_for_user(user_id=user_id)
    clean_title = _clean_text(value=title, name="Title", max_length=MAX_TITLE_LENGTH)
    clean_description = _clean_text(
        value=description, name="Description", max_length=MAX_DESCRIPTION_LENGTH
    )
    valid_photos = _validate_photos(photos=photos)

    post = PortfolioPost.objects.create(
        profile=profile,
        title=clean_title,
        description=clean_description,
        moderation_status=PortfolioPost.ModerationStatus.PENDING,
    )
    PostPhoto.objects.bulk_create(
        [
            PostPhoto(post=post, image=strip_metadata(image), position=position)
            for position, image in enumerate(valid_photos, start=1)
        ]
    )
    return post


@transaction.atomic
def delete_post(*, user_id: int, post_id: int) -> None:
    post = selectors.get_post_for_user(post_id=post_id, user_id=user_id, for_update=True)
    if post is None:
        raise NotFound("Portfolio post not found.")

    photos = list(post.photos.all())
    post.delete()

    def delete_files() -> None:
        for photo in photos:
            photo.image.delete(save=False)

    transaction.on_commit(delete_files)


@transaction.atomic
def update_post(
    *,
    user_id: int,
    post_id: int,
    title: str | None = None,
    description: str | None = None,
    photos: Iterable[UploadedFile] | None = None,
) -> PortfolioPost:
    _get_profile_for_user(user_id=user_id)
    post = selectors.get_post_for_user(post_id=post_id, user_id=user_id, for_update=True)
    if post is None:
        raise NotFound("Portfolio post not found.")

    fields = []
    if title is not None:
        post.title = _clean_text(value=title, name="Title", max_length=MAX_TITLE_LENGTH)
        fields.append("title")
    if description is not None:
        post.description = _clean_text(
            value=description, name="Description", max_length=MAX_DESCRIPTION_LENGTH
        )
        fields.append("description")
    if photos is not None:
        _replace_photos(post=post, photos=_validate_photos(photos=photos))

    if fields:
        fields.append("updated_at")
        post.save(update_fields=list(dict.fromkeys(fields)))

    if not fields and photos is None:
        return post

    return _mark_post_pending(post=post)


@transaction.atomic
def resubmit_post(*, user_id: int, post_id: int) -> PortfolioPost:
    _get_profile_for_user(user_id=user_id)
    post = selectors.get_post_for_user(post_id=post_id, user_id=user_id, for_update=True)
    if post is None:
        raise NotFound("Portfolio post not found.")
    if post.moderation_status != PortfolioPost.ModerationStatus.REJECTED:
        raise Conflict("Only rejected posts can be resubmitted.")
    return _mark_post_pending(post=post)


@transaction.atomic
def approve_post(*, post_id: int, staff_user_id: int, roles: Collection[str]) -> PortfolioPost:
    _ensure_staff(roles=roles)
    post = _get_post_for_review(post_id=post_id)
    post.moderation_status = PortfolioPost.ModerationStatus.APPROVED
    post.rejection_reason = ""
    post.reviewed_at = timezone.now()
    post.reviewed_by_user_id = staff_user_id
    post.save(
        update_fields=[
            "moderation_status",
            "rejection_reason",
            "reviewed_at",
            "reviewed_by_user_id",
            "updated_at",
        ]
    )
    return post


@transaction.atomic
def reject_post(
    *, post_id: int, staff_user_id: int, rejection_reason: str, roles: Collection[str]
) -> PortfolioPost:
    _ensure_staff(roles=roles)
    reason = _clean_rejection_reason(rejection_reason=rejection_reason)
    post = _get_post_for_review(post_id=post_id)
    post.moderation_status = PortfolioPost.ModerationStatus.REJECTED
    post.rejection_reason = reason
    post.reviewed_at = timezone.now()
    post.reviewed_by_user_id = staff_user_id
    post.save(
        update_fields=[
            "moderation_status",
            "rejection_reason",
            "reviewed_at",
            "reviewed_by_user_id",
            "updated_at",
        ]
    )
    return post


def search_workers(
    *, trade_id: int, latitude: Decimal, longitude: Decimal, radius_km: int
) -> list[selectors.WorkerSearchResult]:
    """Clients search workers by trade and distance; only approved portfolios are visible (FP5)."""
    _validate_location(latitude=latitude, longitude=longitude)
    _validate_radius(radius_km=radius_km)
    if trade_id not in selectors.existing_trade_ids(trade_ids=[trade_id]):
        raise NotFound("Trade not found.")
    return selectors.search_workers(
        trade_id=trade_id,
        latitude=float(latitude),
        longitude=float(longitude),
        radius_km=radius_km,
    )
