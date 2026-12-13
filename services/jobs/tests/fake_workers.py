"""A stand-in for the workers service in the jobs tests (M3.2).

The trades, worker profiles and portfolio posts live in the workers service now, so the
tests here cannot create them in a database. This module keeps them in memory and answers the
internal calls of jobs/clients.py with the same JSON as the real endpoints
(services/workers/apps/workers/internal.py). The conftest.py fixture plugs it in front of
sanaa_common.calls, next to the fake auth.

Its functions have the names of the old workers services and selectors (create_profile,
create_post, approve_post, get_profile, update_score), so the tests only changed their
import. The real endpoints are tested in the workers service.
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal

from sanaa_common.exceptions import ApplicationError
from sanaa_common.photo_urls import photo_url

# The trades of the workers data migration (0002_default_trades), with the same ids.
TRADE_NAMES = ["Carpenter", "Electrician", "Mason", "Painter", "Plumber"]


@dataclass(frozen=True)
class Trade:
    id: int
    name: str


@dataclass
class Post:
    id: int
    user_id: int
    title: str
    description: str
    photo_ids: list[int]
    moderation_status: str = "pending"


@dataclass
class Profile:
    id: int
    user_id: int
    bio: str
    trade_ids: list[int]
    base_latitude: Decimal
    base_longitude: Decimal
    search_radius_km: int
    score: float = 0.0
    review_count: int = 0
    posts: list[Post] = field(default_factory=list)


_profiles: dict[int, Profile] = {}  # by user id
_posts: dict[int, Post] = {}
_next = {"profile": 1, "post": 1, "photo": 1}


def reset() -> None:
    _profiles.clear()
    _posts.clear()
    _next.update(profile=1, post=1, photo=1)


def _new_id(kind: str) -> int:
    value = _next[kind]
    _next[kind] += 1
    return value


# ---- what the tests use, with the names of the old workers code ----------------------------


def list_trades() -> list[Trade]:
    return [Trade(id=index, name=name) for index, name in enumerate(TRADE_NAMES, start=1)]


def trade_id(name: str) -> int:
    return TRADE_NAMES.index(name) + 1


def create_profile(
    *,
    user_id: int,
    trade_ids: list[int],
    base_latitude: Decimal,
    base_longitude: Decimal,
    search_radius_km: int,
    bio: str = "",
    roles=None,  # accepted and ignored: the real service checks them
) -> Profile:
    profile = Profile(
        id=_new_id("profile"),
        user_id=user_id,
        bio=bio,
        trade_ids=list(trade_ids),
        base_latitude=Decimal(base_latitude),
        base_longitude=Decimal(base_longitude),
        search_radius_km=search_radius_km,
    )
    _profiles[user_id] = profile
    return profile


def get_profile(*, user_id: int) -> Profile | None:
    return _profiles.get(user_id)


def create_post(*, user_id: int, title: str, description: str, photos=(), **_) -> Post:
    """A pending post with one photo per uploaded file (3 when none is given)."""
    count = len(list(photos)) or 3
    post = Post(
        id=_new_id("post"),
        user_id=user_id,
        title=title,
        description=description,
        photo_ids=[_new_id("photo") for _ in range(count)],
    )
    _posts[post.id] = post
    _profiles[user_id].posts.append(post)
    return post


def approve_post(*, post_id: int, **_) -> Post:
    _posts[post_id].moderation_status = "approved"
    return _posts[post_id]


def delete_post(*, post_id: int) -> None:
    post = _posts.pop(post_id)
    _profiles[post.user_id].posts.remove(post)


def update_score(*, user_id: int, rating: int) -> Profile:
    """Like workers.services.update_score: the average weighted by the number of reviews."""
    if not 1 <= rating <= 5:
        raise ApplicationError("Rating must be between 1 and 5.")
    profile = _profiles[user_id]
    profile.review_count += 1
    profile.score = (profile.score * (profile.review_count - 1) + rating) / profile.review_count
    return profile


# ---- the internal endpoints of workers, as jobs/clients.py calls them ----------------------


def _score(profile: Profile) -> float | None:
    return None if profile.review_count == 0 else round(profile.score, 2)


def _profile_data(profile: Profile) -> dict:
    names = dict(enumerate(TRADE_NAMES, start=1))
    return {
        "user_id": profile.user_id,
        "profile_id": profile.id,
        "bio": profile.bio,
        "trades": [names[trade] for trade in profile.trade_ids],
        "portfolio": [
            {
                "id": post.id,
                "title": post.title,
                "description": post.description,
                "photos": [
                    {"id": photo_id, "image_url": photo_url("post", photo_id)}
                    for photo_id in post.photo_ids
                ],
            }
            for post in profile.posts
            if post.moderation_status == "approved"
        ],
        "score": _score(profile),
        "review_count": profile.review_count,
    }


def _ids(params: dict | None) -> list[int]:
    from sanaa_common.internal import parse_ids

    return parse_ids((params or {}).get("ids"))


def get(path: str, params: dict | None = None):
    """The answer of GET path (None stands for a 404, as in call_service)."""
    if path == "/internal/trades/exists":
        return {"existing": sorted(i for i in _ids(params) if 1 <= i <= len(TRADE_NAMES))}
    if path == "/internal/workers/profiles":
        wanted = set(_ids(params))
        return [_profile_data(p) for user, p in sorted(_profiles.items()) if user in wanted]
    if match := re.fullmatch(r"/internal/workers/profiles/(\d+)/user", path):
        profile_id = int(match[1])
        user = next((p.user_id for p in _profiles.values() if p.id == profile_id), None)
        return None if user is None else {"user_id": user}
    if match := re.fullmatch(r"/internal/workers/(\d+)/can-apply", path):
        profile = _profiles.get(int(match[1]))
        trade = int((params or {})["trade_id"])
        return {"allowed": profile is not None and trade in profile.trade_ids}
    if match := re.fullmatch(r"/internal/workers/(\d+)/search-area", path):
        profile = _profiles.get(int(match[1]))
        if profile is None:
            return None
        return {
            "trade_ids": list(profile.trade_ids),
            "latitude": str(profile.base_latitude),
            "longitude": str(profile.base_longitude),
            "radius_km": str(profile.search_radius_km),
        }
    raise AssertionError(f"The fake workers service has no GET {path}")


def post(path: str, data: dict | None = None):
    """The answer of POST path (None stands for a 404, as in post_service)."""
    if match := re.fullmatch(r"/internal/workers/(\d+)/score-update", path):
        profile = _profiles.get(int(match[1]))
        if profile is None:
            return None
        update_score(user_id=profile.user_id, rating=(data or {})["rating"])
        return {"score": _score(profile), "review_count": profile.review_count}
    raise AssertionError(f"The fake workers service has no POST {path}")
