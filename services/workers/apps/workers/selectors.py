from collections.abc import Iterable
from decimal import Decimal
from typing import NamedTuple, TypedDict

from django.db.models import Prefetch, QuerySet
from sanaa_common.geo import bounding_box, haversine_km

from .models import PortfolioPost, PostPhoto, Trade, WorkerProfile


class SearchArea(TypedDict):
    trade_ids: tuple[int, ...]
    latitude: Decimal
    longitude: Decimal
    radius_km: int


class WorkerSearchResult(NamedTuple):
    profile: WorkerProfile
    distance_km: float


def list_trades() -> QuerySet[Trade]:
    return Trade.objects.all().order_by("name")


def existing_trade_ids(*, trade_ids: Iterable[int]) -> set[int]:
    ids = set(trade_ids)
    if not ids:
        return set()
    return set(Trade.objects.filter(id__in=ids).values_list("id", flat=True))


def get_profile(*, user_id: int, for_update: bool = False) -> WorkerProfile | None:
    queryset = WorkerProfile.objects.prefetch_related("trades")
    if for_update:
        queryset = queryset.select_for_update()
    return queryset.filter(user_id=user_id).first()


def can_apply_to_trade(*, user_id: int, trade_id: int) -> bool:
    return WorkerProfile.objects.filter(user_id=user_id, trades__id=trade_id).exists()


def get_search_area(*, user_id: int) -> SearchArea | None:
    profile = get_profile(user_id=user_id)
    if profile is None:
        return None
    return {
        "trade_ids": tuple(trade.id for trade in profile.trades.all()),
        "latitude": profile.base_latitude,
        "longitude": profile.base_longitude,
        "radius_km": profile.search_radius_km,
    }


def list_posts_for_user(*, user_id: int) -> QuerySet[PortfolioPost]:
    return (
        PortfolioPost.objects.filter(profile__user_id=user_id)
        .prefetch_related("photos")
        .order_by("-created_at", "-id")
    )


def get_post_for_user(
    *, post_id: int, user_id: int, for_update: bool = False
) -> PortfolioPost | None:
    queryset = PortfolioPost.objects.filter(id=post_id, profile__user_id=user_id)
    if for_update:
        queryset = queryset.select_for_update()
    return queryset.first()


def get_post_photo(*, photo_id: int) -> PostPhoto | None:
    return PostPhoto.objects.filter(id=photo_id).first()


def get_post(*, post_id: int, for_update: bool = False) -> PortfolioPost | None:
    queryset = PortfolioPost.objects.filter(id=post_id)
    if for_update:
        queryset = queryset.select_for_update()
    return queryset.first()


def list_posts_for_staff(*, status: str) -> QuerySet[PortfolioPost]:
    queryset = PortfolioPost.objects.filter(moderation_status=status).prefetch_related("photos")
    if status == PortfolioPost.ModerationStatus.PENDING:
        return queryset.order_by("created_at", "id")
    return queryset.order_by("-reviewed_at", "-id")


def profile_exists(*, profile_id: int) -> bool:
    return WorkerProfile.objects.filter(id=profile_id).exists()


def get_user_id_for_profile(*, profile_id: int) -> int | None:
    return WorkerProfile.objects.filter(id=profile_id).values_list("user_id", flat=True).first()


def list_approved_posts_for_profile(*, profile_id: int) -> QuerySet[PortfolioPost]:
    return (
        PortfolioPost.objects.filter(
            profile_id=profile_id, moderation_status=PortfolioPost.ModerationStatus.APPROVED
        )
        .prefetch_related("photos")
        .order_by("-created_at", "-id")
    )


def list_profiles_with_approved_posts(*, user_ids: Iterable[int]) -> list[WorkerProfile]:
    """Profiles of these users with trades and approved posts (and their photos) loaded.

    A fixed number of queries whatever the number of workers: used by the internal
    profiles view, which jobs calls once for a whole list of applicants (M1.2).
    """
    ids = set(user_ids)
    if not ids:
        return []
    approved_posts = PortfolioPost.objects.filter(
        moderation_status=PortfolioPost.ModerationStatus.APPROVED
    ).prefetch_related("photos")
    return list(
        WorkerProfile.objects.filter(user_id__in=ids)
        .prefetch_related(
            "trades", Prefetch("posts", queryset=approved_posts, to_attr="approved_posts")
        )
        .order_by("user_id")
    )


def get_public_profile(*, profile_id: int) -> WorkerProfile | None:
    approved_posts = list_approved_posts_for_profile(profile_id=profile_id)
    return (
        WorkerProfile.objects.prefetch_related(
            "trades", Prefetch("posts", queryset=approved_posts, to_attr="approved_posts")
        )
        .filter(id=profile_id)
        .first()
    )


def search_workers(
    *, trade_id: int, latitude: float, longitude: float, radius_km: float
) -> list[WorkerSearchResult]:
    """Workers of trade_id inside radius_km with an approved post, closest first (FP5)."""
    lat_min, lat_max, lng_min, lng_max = bounding_box(latitude, longitude, radius_km)
    candidates = (
        WorkerProfile.objects.filter(
            trades__id=trade_id,
            posts__moderation_status=PortfolioPost.ModerationStatus.APPROVED,
            base_latitude__range=(lat_min, lat_max),
            base_longitude__range=(lng_min, lng_max),
        )
        .distinct()
        .prefetch_related("trades")
    )
    found = []
    for profile in candidates:
        distance = haversine_km(
            latitude, longitude, float(profile.base_latitude), float(profile.base_longitude)
        )
        if distance <= radius_km:
            found.append((distance, profile.id, WorkerSearchResult(profile, distance)))
    found.sort(key=lambda item: (item[0], item[1]))
    return [result for _, _, result in found]
