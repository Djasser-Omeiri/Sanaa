"""The only door from jobs (and reviews) to the other services (M1.3).

Nothing else in jobs or reviews imports accounts or workers: an import-linter contract checks
it. Every function returns plain data (numbers, strings, small dataclasses), never a model of
another module, so the rest of jobs does not change when the other modules move away.

The user functions already call the auth service over HTTP (M3.1). The workers functions still
call the workers selectors directly; they become HTTP calls in M3.3. Only this file changes:

    existing_trade_ids       -> GET /internal/trades/exists?ids=             (workers)
    can_apply_to_trade       -> GET /internal/workers/{user_id}/can-apply    (workers)
    get_search_area          -> GET /internal/workers/{user_id}/search-area  (workers)
    get_user, get_users      -> GET /internal/users?ids=                     (auth)
    get_profiles             -> GET /internal/workers/profiles?ids=          (workers)
    get_user_id_for_profile  -> GET /internal/workers/profiles/{id}/user     (workers)
    update_worker_score      -> temporary, replaced by the review.created event (M4.6, M4.7)
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import TypedDict

from sanaa_common import calls
from sanaa_common.photo_urls import photo_url

from apps.workers import selectors as worker_selectors
from apps.workers import services as worker_services


@dataclass(frozen=True)
class UserSummary:
    """What jobs needs to know about a user. The phone is only shown to the owner of a
    request (the applicants list and the confirmed worker, FP8)."""

    id: int
    full_name: str
    phone: str | None


@dataclass(frozen=True)
class PortfolioPhoto:
    id: int
    image_url: str


@dataclass(frozen=True)
class PortfolioPost:
    id: int
    title: str
    description: str
    photos: list[PortfolioPhoto]


@dataclass(frozen=True)
class WorkerProfileSummary:
    """A worker profile as jobs sees it: approved portfolio posts only."""

    user_id: int
    profile_id: int
    bio: str
    trades: list[str]  # trade names
    portfolio: list[PortfolioPost]
    score: float | None  # None while the worker has no review (a 0 would look like a bad rating)
    review_count: int


class SearchArea(TypedDict):
    trade_ids: tuple[int, ...]
    latitude: Decimal
    longitude: Decimal
    radius_km: int


# ---- workers -----------------------------------------------------------------------------


def existing_trade_ids(*, trade_ids: Iterable[int]) -> set[int]:
    """The ids among trade_ids that are real trades."""
    return set(worker_selectors.existing_trade_ids(trade_ids=trade_ids))


def can_apply_to_trade(*, user_id: int, trade_id: int) -> bool:
    """True when this worker has a profile that includes this trade."""
    return bool(worker_selectors.can_apply_to_trade(user_id=user_id, trade_id=trade_id))


def get_search_area(*, user_id: int) -> SearchArea | None:
    """The trades, base location and radius of a worker, or None without a profile."""
    area = worker_selectors.get_search_area(user_id=user_id)
    if area is None:
        return None
    return SearchArea(
        trade_ids=tuple(area["trade_ids"]),
        latitude=Decimal(area["latitude"]),
        longitude=Decimal(area["longitude"]),
        radius_km=int(area["radius_km"]),
    )


def _score(profile) -> float | None:
    if profile.review_count == 0:
        return None
    return round(profile.score, 2)


def _profile_summary(profile) -> WorkerProfileSummary:
    return WorkerProfileSummary(
        user_id=profile.user_id,
        profile_id=profile.id,
        bio=profile.bio,
        trades=[trade.name for trade in profile.trades.all()],
        portfolio=[
            PortfolioPost(
                id=post.id,
                title=post.title,
                description=post.description,
                photos=[
                    PortfolioPhoto(id=photo.id, image_url=photo_url("post", photo.id))
                    for photo in post.photos.all()
                ],
            )
            for post in profile.approved_posts
        ],
        score=_score(profile),
        review_count=profile.review_count,
    )


def get_profiles(*, user_ids: Iterable[int]) -> dict[int, WorkerProfileSummary]:
    """{user_id: profile} for the workers among user_ids that have a profile, in one call."""
    profiles = worker_selectors.list_profiles_with_approved_posts(user_ids=user_ids)
    return {profile.user_id: _profile_summary(profile) for profile in profiles}


def get_user_id_for_profile(*, profile_id: int) -> int | None:
    """The user id of a worker profile, or None when the profile does not exist."""
    return worker_selectors.get_user_id_for_profile(profile_id=profile_id)


def update_worker_score(*, user_id: int, rating: int) -> None:
    """Temporary (GP tasks B3.1, B3.3): add a rating to the worker's score.

    It becomes an internal call in M3.3, then the review.created event replaces it (M4.6) and
    M4.7 deletes this function.
    """
    worker_services.update_score(user_id=user_id, rating=rating)


# ---- the auth service (M3.1) -------------------------------------------------------------


def get_users(*, user_ids: Iterable[int]) -> dict[int, UserSummary]:
    """{user_id: summary} for these users, in one call to auth. Unknown ids are left out.

    Raises ServiceUnavailable (503) when auth does not answer: a page that needs the names
    does not show half of them.
    """
    ids = sorted(set(user_ids))
    if not ids:
        return {}
    rows = calls.call_service("auth", "/internal/users", {"ids": ",".join(map(str, ids))}) or []
    return {
        row["id"]: UserSummary(id=row["id"], full_name=row["full_name"], phone=row["phone"])
        for row in rows
    }


def get_user(*, user_id: int) -> UserSummary | None:
    """One user, or None when the id is unknown."""
    return get_users(user_ids=[user_id]).get(user_id)
