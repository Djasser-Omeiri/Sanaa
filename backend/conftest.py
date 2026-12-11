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
