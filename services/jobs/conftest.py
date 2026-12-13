import pytest
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    return APIClient()


class Outbox:
    """The events saved in the outbox, as a list of (name, data) in the order they were saved.

    It reads the OutboxEvent rows each time, so a rolled-back action shows nothing. Since M4.1
    events.publish itself checks each event against its contract (M3.5).
    """

    def rows(self) -> list[tuple[str, dict]]:
        from apps.jobs.models import OutboxEvent

        return [(event.name, event.data) for event in OutboxEvent.objects.order_by("id")]

    def clear(self) -> None:
        """Forget the events of the set-up, so a test checks only those of its own step."""
        from apps.jobs.models import OutboxEvent

        OutboxEvent.objects.all().delete()

    def __iter__(self):
        return iter(self.rows())

    def __len__(self):
        return len(self.rows())

    def __eq__(self, other):
        return self.rows() == list(other)

    def __repr__(self):
        return repr(self.rows())


@pytest.fixture
def published(db):
    """The events that jobs published (M1.3), read from the outbox (M4.1)."""
    return Outbox()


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
