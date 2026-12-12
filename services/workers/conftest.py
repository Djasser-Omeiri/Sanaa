import pytest
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture(autouse=True)
def media_in_tmp(settings, tmp_path):
    """Uploaded test photos go to a temporary folder, not to the real media folder."""
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture(autouse=True)
def fake_auth(monkeypatch):
    """The auth service of the tests (M3.1): users in memory, answered to call_service.

    Every test starts with no user. Workers may call auth only for the names
    (GET /internal/users): any other call fails the test (M3.2, "no workers request calls
    auth except the batch names call"). Each call is recorded in fake_auth.calls.
    """
    from sanaa_common import calls
    from sanaa_common.internal import parse_ids

    from tests import fake_auth as auth

    auth.reset()
    auth.calls = []

    def call_service(service, path, params=None):
        auth.calls.append((service, path))
        if service == "auth" and path == "/internal/users":
            return auth.internal_users(parse_ids((params or {}).get("ids")))
        raise AssertionError(f"Unexpected call to the {service} service: {path}")

    monkeypatch.setattr(calls, "call_service", call_service)
    return auth
