"""The only door from jobs (and reviews) to the other services (M1.3).

Nothing else in jobs or reviews calls another service: an import-linter contract checks it.
Every function returns plain data (numbers, strings, small dataclasses), never a model of
another service, so the rest of jobs did not change when the other modules moved away.

Since M3.2 every function is an HTTP call (sanaa_common.calls), to these endpoints:

    existing_trade_ids       -> GET  /internal/trades/exists?ids=                  (workers)
    can_apply_to_trade       -> GET  /internal/workers/{user_id}/can-apply?trade_id= (workers)
    get_search_area          -> GET  /internal/workers/{user_id}/search-area       (workers)
    get_profiles             -> GET  /internal/workers/profiles?ids=               (workers)
    get_user_id_for_profile  -> GET  /internal/workers/profiles/{id}/user          (workers)
    update_worker_score      -> POST /internal/workers/{user_id}/score-update      (workers)
                                temporary: the review.created event replaces it (M4.6, M4.7)
    get_user, get_users      -> GET  /internal/users?ids=                          (auth)

A 404 means "none" (no profile, unknown id). When a service does not answer, the call raises
ServiceUnavailable and the page answers 503 with a message, never half a page.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import TypedDict

from sanaa_common import calls
from sanaa_common.exceptions import NotFound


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


# ---- the workers service (M3.2) ----------------------------------------------------------


def _ids_param(ids: Iterable[int]) -> str:
    return ",".join(map(str, sorted(set(ids))))


def existing_trade_ids(*, trade_ids: Iterable[int]) -> set[int]:
    """The ids among trade_ids that are real trades."""
    ids = _ids_param(trade_ids)
    if not ids:
        return set()
    answer = calls.call_service("workers", "/internal/trades/exists", {"ids": ids}) or {}
    return set(answer.get("existing", []))


def can_apply_to_trade(*, user_id: int, trade_id: int) -> bool:
    """True when this worker has a profile that includes this trade."""
    answer = calls.call_service(
        "workers", f"/internal/workers/{user_id}/can-apply", {"trade_id": trade_id}
    )
    return bool(answer and answer.get("allowed"))


def get_search_area(*, user_id: int) -> SearchArea | None:
    """The trades, base location and radius of a worker, or None without a profile."""
    area = calls.call_service("workers", f"/internal/workers/{user_id}/search-area")
    if area is None:
        return None
    return SearchArea(
        trade_ids=tuple(area["trade_ids"]),
        latitude=Decimal(area["latitude"]),
        longitude=Decimal(area["longitude"]),
        radius_km=int(area["radius_km"]),
    )


def _profile_summary(row: dict) -> WorkerProfileSummary:
    return WorkerProfileSummary(
        user_id=row["user_id"],
        profile_id=row["profile_id"],
        bio=row["bio"],
        trades=list(row["trades"]),
        portfolio=[
            PortfolioPost(
                id=post["id"],
                title=post["title"],
                description=post["description"],
                # signed links made by workers, opened through Traefik (M3.2)
                photos=[
                    PortfolioPhoto(id=photo["id"], image_url=photo["image_url"])
                    for photo in post["photos"]
                ],
            )
            for post in row["portfolio"]
        ],
        score=row["score"],
        review_count=row["review_count"],
    )


def get_profiles(*, user_ids: Iterable[int]) -> dict[int, WorkerProfileSummary]:
    """{user_id: profile} for the workers among user_ids that have a profile, in one call."""
    ids = _ids_param(user_ids)
    if not ids:
        return {}
    rows = calls.call_service("workers", "/internal/workers/profiles", {"ids": ids}) or []
    return {row["user_id"]: _profile_summary(row) for row in rows}


def get_user_id_for_profile(*, profile_id: int) -> int | None:
    """The user id of a worker profile, or None when the profile does not exist."""
    answer = calls.call_service("workers", f"/internal/workers/profiles/{profile_id}/user")
    return answer["user_id"] if answer else None


def update_worker_score(*, user_id: int, rating: int) -> None:
    """Temporary (GP tasks B3.1, B3.3): add a rating to the worker's score.

    An internal POST since M3.2. M4.6 replaces it with the review.created event, and M4.7
    deletes this function. No profile (404) is an error here: a confirmed worker always has
    one.
    """
    answer = calls.post_service(
        "workers", f"/internal/workers/{user_id}/score-update", {"rating": rating}
    )
    if answer is None:
        raise NotFound("Worker profile not found.")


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
