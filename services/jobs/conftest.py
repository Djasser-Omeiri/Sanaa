import pytest
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def published(monkeypatch):
    """Records every event that jobs publishes (M1.3), as a list of (name, data).

    Each event is also checked against its contract (M3.5), so a test fails as soon as an
    event carries a field the consumers do not expect. Events go out only when the
    transaction commits: use it with
    django_capture_on_commit_callbacks(execute=True) to run the commit callbacks in a test.
    """
    from sanaa_common import contracts

    from apps.jobs import events

    calls: list[tuple[str, dict]] = []

    def publish(name, data):
        # M3.5: every event published in a test must follow its contract
        # (libs/sanaa_common/sanaa_common/contracts/events/<name>.json).
        contracts.validate_event(name, data)
        calls.append((name, data))

    monkeypatch.setattr(events, "publish", publish)
    return calls


@pytest.fixture(autouse=True)
def fake_services(monkeypatch):
    """The other services of the tests: auth (M3.1) and workers (M3.2), both in memory.

    Every test starts empty. They answer sanaa_common.calls like the real services; any
    other call fails the test, so a missing fake is seen at once. Each call is recorded in
    fake_services.calls as (method, service, path).
    """
    from types import SimpleNamespace

    from sanaa_common import calls as service_calls
    from sanaa_common.internal import parse_ids

    from tests import fake_auth, fake_workers

    fake_auth.reset()
    fake_workers.reset()
    recorded: list[tuple[str, str, str]] = []

    def call_service(service, path, params=None):
        recorded.append(("GET", service, path))
        if service == "auth" and path == "/internal/users":
            return fake_auth.internal_users(parse_ids((params or {}).get("ids")))
        if service == "workers":
            return fake_workers.get(path, params)
        raise AssertionError(f"Unexpected call to the {service} service: {path}")

    def post_service(service, path, data=None):
        recorded.append(("POST", service, path))
        if service == "workers":
            return fake_workers.post(path, data)
        raise AssertionError(f"Unexpected POST to the {service} service: {path}")

    monkeypatch.setattr(service_calls, "call_service", call_service)
    monkeypatch.setattr(service_calls, "post_service", post_service)
    return SimpleNamespace(auth=fake_auth, workers=fake_workers, calls=recorded)


@pytest.fixture
def fake_auth(fake_services):
    """The fake auth service (M3.1), for the tests that ask for it by name."""
    return fake_services.auth
