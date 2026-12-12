"""A stand-in for the auth service in the tests of a service (M3.1, copied for workers in M3.2).

The users live in the auth service now, so the tests here cannot create them in a database.
This module keeps users in memory, gives each one a real RS256 token (make_token, signed with
the public test key pair, the user id written as text like the real auth service), and
answers the GET /internal/users calls of workers (the fake_auth fixture in conftest.py plugs
it in front of sanaa_common.calls.call_service).

It has the same register_user and issue_tokens as the old accounts services, so the tests
only changed their import.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field

from sanaa_common.testing import make_token


@dataclass
class FakeUser:
    id: int
    full_name: str
    phone: str | None = None
    email: str | None = None
    roles: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class AuthResult:
    user: FakeUser
    access: str
    refresh: str = ""


_users: dict[int, FakeUser] = {}
_next_id = [1]


def reset() -> None:
    _users.clear()
    _next_id[0] = 1


def create_user(
    *,
    full_name: str,
    phone: str | None = None,
    email: str | None = None,
    roles: Iterable[str] = (),
    password: str | None = None,  # accepted and ignored: no password check here
) -> FakeUser:
    user = FakeUser(
        id=_next_id[0], full_name=full_name, phone=phone, email=email, roles=list(roles)
    )
    _users[user.id] = user
    _next_id[0] += 1
    return user


def register_user(
    *,
    full_name: str,
    role: str,
    password: str | None = None,
    phone: str | None = None,
    email: str | None = None,
    language: str = "fr",
) -> AuthResult:
    """Like accounts.services.register_user: a new user with one role, and a token."""
    user = create_user(full_name=full_name, phone=phone, email=email, roles=[role])
    return AuthResult(user=user, access=token(user))


def add_role(user: FakeUser, role: str) -> None:
    """A role given later (in the real system: by the admin or create_staff)."""
    if role not in user.roles:
        user.roles.append(role)


def token(user: FakeUser) -> str:
    """An access token with the user's current roles."""
    return make_token(user.id, user.roles)


def issue_tokens(*, user: FakeUser) -> tuple[str, str]:
    """Like accounts.services.issue_tokens: (access, refresh)."""
    return token(user), ""


def by_phone(phone: str) -> FakeUser:
    return next(user for user in _users.values() if user.phone == phone)


def internal_users(ids: Iterable[int]) -> list[dict]:
    """What the auth service answers to GET /internal/users?ids=."""
    return [
        {"id": user.id, "full_name": user.full_name, "phone": user.phone}
        for user_id in sorted(set(ids))
        if (user := _users.get(user_id)) is not None
    ]
