"""Internal endpoints of workers (M1.2): for other services only, never for the browser.

They answer what jobs asks workers today (section 5 of the plan). Each view has no user
token: only a service that sends the shared X-Service-Token gets in (sanaa_common.internal).
They are mounted under /internal/ by config/urls.py and left out of the public schema.
"""

from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView
from sanaa_common.exceptions import ApplicationError, NotFound
from sanaa_common.internal import InternalOnly, parse_id, parse_ids
from sanaa_common.photo_urls import photo_url

from . import selectors, services


class _InternalApi(APIView):
    authentication_classes = []
    permission_classes = [InternalOnly]


def _score(profile) -> float | None:
    """The score rounded to 2 decimals, or None while there is no review (as in GP C2.3)."""
    if profile.review_count == 0:
        return None
    return round(profile.score, 2)


def _profile_data(profile) -> dict:
    return {
        "user_id": profile.user_id,
        "profile_id": profile.id,
        "bio": profile.bio,
        "trades": [trade.name for trade in profile.trades.all()],
        "portfolio": [
            {
                "id": post.id,
                "title": post.title,
                "description": post.description,
                "photos": [
                    {"id": photo.id, "image_url": photo_url("post", photo.id)}
                    for photo in post.photos.all()
                ],
            }
            for post in profile.approved_posts
        ],
        "score": _score(profile),
        "review_count": profile.review_count,
    }


@extend_schema(exclude=True)
class TradesExistsApi(_InternalApi):
    """GET /internal/trades/exists?ids=1,2,3 -> {"existing": [1, 3]}"""

    def get(self, request):
        ids = parse_ids(request.query_params.get("ids"))
        existing = selectors.existing_trade_ids(trade_ids=ids)
        return Response({"existing": sorted(existing)})


@extend_schema(exclude=True)
class CanApplyApi(_InternalApi):
    """GET /internal/workers/{user_id}/can-apply?trade_id= -> {"allowed": true}"""

    def get(self, request, user_id: int):
        trade_id = parse_id(request.query_params.get("trade_id"), name="trade_id")
        allowed = selectors.can_apply_to_trade(user_id=user_id, trade_id=trade_id)
        return Response({"allowed": allowed})


@extend_schema(exclude=True)
class SearchAreaApi(_InternalApi):
    """GET /internal/workers/{user_id}/search-area -> the area, or 404 without a profile."""

    def get(self, request, user_id: int):
        area = selectors.get_search_area(user_id=user_id)
        if area is None:
            raise NotFound("Worker profile not found.")
        return Response(
            {
                "trade_ids": list(area["trade_ids"]),
                # Decimals as strings, so no precision is lost on the way.
                "latitude": str(area["latitude"]),
                "longitude": str(area["longitude"]),
                "radius_km": str(area["radius_km"]),
            }
        )


@extend_schema(exclude=True)
class ProfilesApi(_InternalApi):
    """GET /internal/workers/profiles?ids=1,2 -> one item per worker that has a profile.

    Replaces the get_profile and list_approved_posts_for_profile calls that list_applicants
    makes for each applicant: one call for the whole list. Names and phones are not here:
    they come from GET /internal/users.
    """

    def get(self, request):
        ids = parse_ids(request.query_params.get("ids"))
        profiles = selectors.list_profiles_with_approved_posts(user_ids=ids)
        return Response([_profile_data(profile) for profile in profiles])


@extend_schema(exclude=True)
class ProfileUserApi(_InternalApi):
    """GET /internal/workers/profiles/{profile_id}/user -> {"user_id": 7}, or 404.

    The public review list receives a profile id, but reviews are stored by user id.
    """

    def get(self, request, profile_id: int):
        user_id = selectors.get_user_id_for_profile(profile_id=profile_id)
        if user_id is None:
            raise NotFound("Worker profile not found.")
        return Response({"user_id": user_id})


@extend_schema(exclude=True)
class ScoreUpdateApi(_InternalApi):
    """POST /internal/workers/{user_id}/score-update {"rating": 4} -> the new score.

    TEMPORARY (M3.2, step 5): the reviews code of the jobs side calls it after a review, as
    create_review called update_score of workers before the split (GP tasks B3.1, B3.3).
    M4.6 replaces it with the review.created event and deletes this endpoint.
    404 when the worker has no profile, 400 for a rating that is not 1 to 5.
    """

    def post(self, request, user_id: int):
        rating = request.data.get("rating") if hasattr(request.data, "get") else None
        if isinstance(rating, bool) or not isinstance(rating, int):
            raise ApplicationError("rating must be a whole number from 1 to 5.")
        profile = services.update_score(user_id=user_id, rating=rating)
        return Response({"score": _score(profile), "review_count": profile.review_count})
