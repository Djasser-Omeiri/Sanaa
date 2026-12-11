"""The only door from workers to the other services (M1.2).

Nothing else in workers imports accounts: an import-linter contract checks it. Today, in
the monolith, this file calls accounts directly. From M3.1 it calls
GET /internal/users?ids= on the auth service instead, and the rest of workers does not change.
"""

from collections.abc import Iterable

from apps.accounts import services as account_services


def get_user_names(*, user_ids: Iterable[int]) -> dict:
    """{user_id: summary with .full_name} for these users, in one call. Unknown ids are left out.

    Call it once for a whole page, never once per worker.
    """
    return account_services.get_summaries(user_ids=user_ids)
