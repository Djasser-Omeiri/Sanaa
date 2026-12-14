"""call_service: headers, timeouts, 404 as None, and 503 when the other service fails."""

import pytest
import requests
from django.core.exceptions import ImproperlyConfigured

from sanaa_common import calls
from sanaa_common.exceptions import ServiceUnavailable


class _Response:
    def __init__(self, status_code=200, body=None, json_ok=True):
        self.status_code = status_code
        self._body = body
        self._json_ok = json_ok

    def json(self):
        if not self._json_ok:
            raise ValueError("not JSON")
        return self._body


@pytest.fixture
def fake_get(monkeypatch):
    """Replace requests.get and record what call_service sends."""
    sent = {}

    def install(result):
        def get(url, params=None, headers=None, timeout=None):
            sent.update(url=url, params=params, headers=headers, timeout=timeout)
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(calls.requests, "get", get)
        return sent

    return install


def test_success_returns_the_json_and_sends_token_and_timeouts(fake_get):
    sent = fake_get(_Response(200, {"allowed": True}))
    assert calls.call_service("workers", "/internal/x", {"id": 1}) == {"allowed": True}
    assert sent["url"] == "http://workers.test:8002/internal/x"
    assert sent["params"] == {"id": 1}
    assert sent["headers"]["X-Service-Token"] == "test-internal-token"
    assert sent["timeout"] == (1, 3)  # 1 s to connect, 3 s to read


def test_the_request_id_follows_the_call(api_client, fake_get):
    sent = fake_get(_Response(200, {"ok": 1}))
    api_client.get("/call-workers", HTTP_X_REQUEST_ID="trace-42")
    assert sent["headers"]["X-Request-Id"] == "trace-42"


def test_no_request_id_outside_a_request(fake_get):
    sent = fake_get(_Response(200, {}))
    calls.call_service("workers", "/internal/x")
    assert "X-Request-Id" not in sent["headers"]


def test_404_gives_none(fake_get):
    fake_get(_Response(404))
    assert calls.call_service("workers", "/internal/x") is None


@pytest.mark.parametrize(
    "result",
    [
        requests.Timeout("too slow"),
        requests.ConnectionError("refused"),
        _Response(500),
        _Response(403),
        _Response(200, json_ok=False),
    ],
)
def test_any_failure_raises_service_unavailable(fake_get, result):
    fake_get(result)
    with pytest.raises(ServiceUnavailable):
        calls.call_service("workers", "/internal/x")


def test_a_view_answers_503_with_a_message_when_the_other_service_is_down(api_client, fake_get):
    fake_get(requests.Timeout("too slow"))
    r = api_client.get("/call-workers")
    assert r.status_code == 503
    assert r.json() == {"message": "The workers service is not available. Try again later."}


def test_a_real_refused_connection_gives_503(settings):
    settings.SERVICE_URLS = {"workers": "http://127.0.0.1:9"}  # nothing listens there
    with pytest.raises(ServiceUnavailable):
        calls.call_service("workers", "/internal/x")


def test_an_unknown_service_is_a_configuration_error():
    with pytest.raises(ImproperlyConfigured):
        calls.call_service("nobody", "/internal/x")


# ---- post_service (M3.2): the same rules for a POST ----
@pytest.fixture
def fake_post(monkeypatch):
    """Replace requests.post and record what post_service sends."""
    sent = {"count": 0}

    def install(result):
        def post(url, json=None, headers=None, timeout=None):
            sent["count"] += 1
            sent.update(url=url, json=json, headers=headers, timeout=timeout)
            if isinstance(result, Exception):
                raise result
            return result

        monkeypatch.setattr(calls.requests, "post", post)
        return sent

    return install


def test_post_sends_json_token_and_timeouts(fake_post, settings):
    sent = fake_post(_Response(200, {"ok": True}))
    answer = calls.post_service("workers", "/internal/workers/7/search-area", {"radius_km": 10})
    assert answer == {"ok": True}
    assert sent["url"] == "http://workers.test:8002/internal/workers/7/search-area"
    assert sent["json"] == {"radius_km": 10}
    assert sent["headers"]["X-Service-Token"] == settings.INTERNAL_SERVICE_TOKEN
    assert sent["timeout"] == calls.TIMEOUT


def test_post_404_gives_none(fake_post):
    fake_post(_Response(404, {"message": "no profile"}))
    assert calls.post_service("workers", "/internal/x", {}) is None


@pytest.mark.parametrize(
    "result",
    [requests.ConnectionError("down"), requests.Timeout("slow"), _Response(500, {})],
)
def test_a_failed_post_raises_service_unavailable_and_is_not_retried(fake_post, result):
    sent = fake_post(result)
    with pytest.raises(ServiceUnavailable):
        calls.post_service("workers", "/internal/x", {"rating": 1})
    assert sent["count"] == 1  # a write is never sent twice
