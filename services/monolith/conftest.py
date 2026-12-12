import pytest
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def published(monkeypatch):
    """Records every event that jobs publishes (M1.3), as a list of (name, data).

    Events go out only when the transaction commits: use it with
    django_capture_on_commit_callbacks(execute=True) to run the commit callbacks in a test.
    """
    from apps.jobs import events

    calls: list[tuple[str, dict]] = []
    monkeypatch.setattr(events, "publish", lambda name, data: calls.append((name, data)))
    return calls


@pytest.fixture(autouse=True)
def fake_auth(monkeypatch):
    """The auth service of the tests (M3.1): users in memory, answered to call_service.

    Every test starts with no user. Any call to another service than auth fails the test, so
    a missing fake is seen at once.
    """
    from sanaa_common import calls
    from sanaa_common.internal import parse_ids

    from tests import fake_auth as auth

    auth.reset()

    def call_service(service, path, params=None):
        if service == "auth" and path == "/internal/users":
            return auth.internal_users(parse_ids((params or {}).get("ids")))
        raise AssertionError(f"Unexpected call to the {service} service: {path}")

    monkeypatch.setattr(calls, "call_service", call_service)
    return auth
