"""The common pieces every service needs (M1.1): /health and the request id."""

import logging

import pytest
from django.db import OperationalError
from django.http import HttpResponse
from django.test import RequestFactory
from sanaa_common import health
from sanaa_common.middleware import RequestIdLogFilter, RequestIdMiddleware, get_request_id


# ---- /health ----
@pytest.mark.django_db
def test_health_is_ok_without_any_token(api_client):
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


# ---- request id ----
@pytest.mark.django_db
def test_a_request_id_is_created_and_returned(api_client):
    r = api_client.get("/health")
    assert len(r["X-Request-Id"]) == 32  # uuid4 hex


@pytest.mark.django_db
def test_the_request_id_sent_by_the_caller_is_kept(api_client):
    r = api_client.get("/health", HTTP_X_REQUEST_ID="abc-123")
    assert r["X-Request-Id"] == "abc-123"


@pytest.mark.django_db
def test_an_unsafe_request_id_is_replaced(api_client):
    r = api_client.get("/health", HTTP_X_REQUEST_ID="bad id\nfake log line")
    assert r["X-Request-Id"] != "bad id\nfake log line"
    assert len(r["X-Request-Id"]) == 32


def test_log_lines_carry_the_request_id():
    seen = []

    def view(request):
        record = logging.LogRecord("x", logging.INFO, __file__, 1, "hello", None, None)
        RequestIdLogFilter().filter(record)
        seen.append(record.request_id)
        return HttpResponse()

    request = RequestFactory().get("/", HTTP_X_REQUEST_ID="trace-42")
    RequestIdMiddleware(view)(request)
    assert seen == ["trace-42"]
    assert get_request_id() == "-"  # cleared after the request
