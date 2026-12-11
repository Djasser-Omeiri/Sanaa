"""Clients for inter-service communication (M1.1, M1.3).

Provides batch operations for accounts data that workers service needs,
without importing account_selectors directly.
"""


def get_user_names(*, user_ids) -> dict:
    """Return {id: summary} for these user ids, in one query.

    Used by WorkerSearchApi to get user names for search results.
    Call once with all the ids of the page, not once per worker.
    """
    from .models import WorkerProfile, Trade
    from .selectors import get_profile, get_public_profile

    # Batch fetch profiles for these user ids
    profiles = WorkerProfile.objects.filter(user_id__in=user_ids)
    profile_map = {p.user_id: p for p in profiles}

    result = {}
    for uid in user_ids:
        if uid in profile_map:
            profile = profile_map[uid]
            # Get trade names
            trade_names = ", ".join(t.name for t in profile.trades.all()) if profile.trades.exists() else ""
            # Get approved posts for portfolio
            from .selectors import list_approved_posts_for_profile
            approved_posts = list_approved_posts_for_profile(profile_id=profile.id)
            portfolio = [
                {
                    "id": p.id,
                    "title": p.title,
                    "description": p.description,
                    "image_url": p.photos.first().image.url if p.photos.exists() else None,
                }
                for p in approved_posts
            ]
            result[uid] = {
                "user_id": profile.user_id,
                "profile_id": profile.id,
                "bio": profile.bio,
                "trade_names": trade_names,
                "score": round(profile.score, 2) if profile.score is not None and profile.review_count > 0 else None,
                "review_count": profile.review_count,
                "portfolio": portfolio,
            }
        else:
            result[uid] = {
                "user_id": uid,
                "profile_id": None,
                "bio": "",
                "trade_names": "",
                "score": None,
                "review_count": 0,
                "portfolio": [],
            }

    return result