"""Clients for inter-service communication (M1.1, M1.3).

Provides batch operations for accounts data that other services need,
without importing account_selectors directly.
"""


def get_user_names(*, user_ids) -> list[dict]:
    """Return [{id, full_name, phone}] for these user ids, ordered by id.
    
    Unknown ids are simply left out. Used by jobs to get applicant names.
    """
    from .models import User

    ids = set(user_ids)
    if not ids:
        return []
    users = list(User.objects.filter(id__in=ids).order_by("id"))
    return [
        {"id": u.id, "full_name": u.full_name, "phone": str(u.phone) if u.phone else None}
        for u in users
    ]


def get_user(*, user_id: int) -> dict | None:
    """Return {id, full_name, phone} for a single user, or None."""
    from .models import User
    try:
        u = User.objects.get(id=user_id)
        return {"id": u.id, "full_name": u.full_name, "phone": str(u.phone) if u.phone else None}
    except Exception:
        return None