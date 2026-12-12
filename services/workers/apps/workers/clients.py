"""The only door from workers to the other services (M1.2).

Nothing else in workers imports another service: an import-linter contract checks it. Since
M3.1 the names come from the auth service, GET /internal/users?ids=, and the rest of workers
did not change.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from sanaa_common import calls


@dataclass(frozen=True)
class UserName:
    """What workers shows about a user: the name only, never the phone number."""

    user_id: int
    full_name: str


def get_user_names(*, user_ids: Iterable[int]) -> dict[int, UserName]:
    """{user_id: UserName} for these users, in one call to auth. Unknown ids are left out.

    Call it once for a whole page, never once per worker. Raises ServiceUnavailable (503)
    when auth does not answer.
    """
    ids = sorted(set(user_ids))
    if not ids:
        return {}
    rows = calls.call_service("auth", "/internal/users", {"ids": ",".join(map(str, ids))}) or []
    return {row["id"]: UserName(user_id=row["id"], full_name=row["full_name"]) for row in rows}
