"""Exception mapping and /health."""

import pytest
from django.db import OperationalError

from sanaa_common import health


@pytest.mark.parametrize(
    "kind, status",
    [("bad", 400), ("forbidden", 403), ("missing", 404), ("conflict", 409), ("unavailable", 503)],
)
def test_every_application_error_becomes_its_status_and_a_message(api_client, kind, status):
    r = api_client.get(f"/raise/{kind}")
    assert r.status_code == status
    assert r.json() == {"message": f"{kind} happened"}


@pytest.mark.django_db
def test_health_is_200_without_a_token(api_client):
    r = api_client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


class _BrokenConnection:
    def cursor(self):
        raise OperationalError("connection refused")


def test_health_is_503_when_the_database_does_not_answer(api_client, monkeypatch):
    monkeypatch.setattr(health, "connection", _BrokenConnection())
    r = api_client.get("/health")
    assert r.status_code == 503
    assert "message" in r.json()


def test_every_response_carries_a_request_id(api_client):
    r = api_client.get("/raise/bad", HTTP_X_REQUEST_ID="trace-1")
    assert r["X-Request-Id"] == "trace-1"
