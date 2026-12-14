"""M5.4: services find each other by name through Consul.

- discover() asks Consul for the passing instances, takes them in turn and keeps the answer
  ten seconds; without CONSUL_HOST it uses settings.SERVICE_URLS;
- no passing instance gives ServiceUnavailable (503) with the usual message;
- call_service sends "Host: <service>" and, when an instance cannot even be connected to,
  gives the call to the next instance (nothing was sent), never after a request was sent.

The Consul answers are faked; the "one instance is down" tests use real sockets.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import requests
from django.core.exceptions import ImproperlyConfigured

from sanaa_common import calls, discovery
from sanaa_common.exceptions import ServiceUnavailable

A = "http://10.0.0.5:8002"
B = "http://10.0.0.6:8002"
MESSAGE = "The workers service is not available. Try again later."


def entry(address, port=8002, node="10.0.0.1"):
    """One element of Consul's answer to GET /v1/health/service/<name>?passing=true."""
    return {"Node": {"Address": node}, "Service": {"Address": address, "Port": port}}


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class FakeConsul:
    """Replaces discovery.ask_consul: records the questions and gives the set answer."""

    def __init__(self, *urls):
        self.urls = list(urls)
        self.down = False
        self.asked = []

    def __call__(self, base, service):
        self.asked.append((base, service))
        if self.down:
            raise requests.ConnectionError("Consul is down")
        return list(self.urls)


@pytest.fixture(autouse=True)
def fresh(monkeypatch, settings):
    discovery.clear()
    clock = Clock()
    monkeypatch.setattr(discovery, "_clock", clock)
    settings.CONSUL_HOST = "consul"
    settings.CONSUL_PORT = 8500
    yield clock
    discovery.clear()


@pytest.fixture
def consul(monkeypatch):
    fake = FakeConsul(A, B)
    monkeypatch.setattr(discovery, "ask_consul", fake)
    return fake


# ---------------------------------------------------------------- asking Consul
def test_ask_consul_asks_the_passing_instances_and_reads_their_addresses(monkeypatch):
    sent = {}

    class Answer:
        def raise_for_status(self):
            pass

        def json(self):
            return [entry("10.0.0.6"), entry("10.0.0.5"), entry("", node="10.0.0.9")]

    def get(url, params=None, timeout=None):
        sent.update(url=url, params=params, timeout=timeout)
        return Answer()

    monkeypatch.setattr(discovery.requests, "get", get)
    urls = discovery.ask_consul("http://consul:8500", "workers")

    assert sent == {
        "url": "http://consul:8500/v1/health/service/workers",
        "params": {"passing": "true"},
        "timeout": discovery.CONSUL_TIMEOUT,
    }
    # sorted, and an empty service address means the node's address (Consul's rule)
    assert urls == ["http://10.0.0.5:8002", "http://10.0.0.6:8002", "http://10.0.0.9:8002"]


def test_discover_uses_consul_host_and_port_from_the_settings(consul, settings):
    settings.CONSUL_HOST, settings.CONSUL_PORT = "100.126.247.77", 8500
    discovery.discover("workers")
    assert consul.asked == [("http://100.126.247.77:8500", "workers")]


# ---------------------------------------------------------------- in turn, kept 10 s
def test_two_instances_are_used_in_turn(consul):
    assert [discovery.discover("workers") for _ in range(4)] == [A, B, A, B]


def test_the_answer_is_kept_ten_seconds(consul, fresh):
    for _ in range(5):
        discovery.discover("workers")
    assert len(consul.asked) == 1  # five calls, one question

    fresh.now += 9.9
    discovery.discover("workers")
    assert len(consul.asked) == 1

    fresh.now += 0.2  # 10.1 s after the first answer
    discovery.discover("workers")
    assert len(consul.asked) == 2


def test_a_stopped_instance_leaves_within_the_cache_time(consul, fresh):
    discovery.discover("workers")
    consul.urls = [B]  # A stopped: M5.1 deregistered it, Consul lists only B
    fresh.now += discovery.CACHE_SECONDS + 0.1
    assert {discovery.discover("workers") for _ in range(4)} == {B}


def test_each_service_has_its_own_answer(consul):
    discovery.discover("workers")
    discovery.discover("auth")
    assert [service for _, service in consul.asked] == ["workers", "auth"]


# ---------------------------------------------------------------- nothing passing
def test_no_passing_instance_raises_service_unavailable_with_the_message(consul):
    consul.urls = []
    with pytest.raises(ServiceUnavailable) as raised:
        discovery.discover("workers")
    assert raised.value.message == MESSAGE


def test_an_empty_answer_is_not_kept(consul):
    consul.urls = []
    with pytest.raises(ServiceUnavailable):
        discovery.discover("workers")
    consul.urls = [A]  # an instance comes back: found at the next call, not 10 s later
    assert discovery.discover("workers") == A


def test_consul_down_uses_the_last_known_instances(consul, fresh):
    discovery.discover("workers")
    consul.down = True
    fresh.now += discovery.CACHE_SECONDS + 1
    assert discovery.discover("workers") in {A, B}
    asked = len(consul.asked)
    discovery.discover("workers")
    assert len(consul.asked) == asked  # kept again for ten seconds, not asked at every call


def test_consul_down_and_nothing_known_raises_service_unavailable(consul):
    consul.down = True
    with pytest.raises(ServiceUnavailable):
        discovery.discover("workers")


def test_forget_drops_one_instance_and_then_asks_consul_again(consul):
    discovery.discover("workers")
    discovery.forget("workers", A)
    assert {discovery.discover("workers") for _ in range(3)} == {B}
    discovery.forget("workers", B)
    discovery.discover("workers")
    assert len(consul.asked) == 2  # none left: asked again


# ---------------------------------------------------------------- without Consul
def test_without_consul_host_the_settings_give_the_address(consul, settings):
    settings.CONSUL_HOST = ""
    assert discovery.discover("workers") == "http://workers.test:8002"  # tests/settings.py
    assert consul.asked == []


def test_without_consul_host_an_unknown_service_is_a_configuration_error(settings):
    settings.CONSUL_HOST = ""
    with pytest.raises(ImproperlyConfigured, match="CONSUL_HOST"):
        discovery.discover("nobody")


# ---------------------------------------------------------------- call_service with Consul
class Recorder:
    """Replaces requests.get / requests.post; failures can be set per base URL."""

    def __init__(self, failures=None):
        self.failures = failures or {}
        self.sent = []

    def __call__(self, url, headers=None, timeout=None, **kwargs):
        self.sent.append((url, headers))
        for base, error in self.failures.items():
            if url.startswith(base):
                raise error
        return Answer200()


class Answer200:
    status_code = 200

    def json(self):
        return {"ok": True}


def refused():
    """The error requests raises when nothing listens on the port (as urllib3 builds it)."""
    from urllib3.exceptions import MaxRetryError, NewConnectionError

    cause = NewConnectionError(None, "Connection refused")
    return requests.ConnectionError(MaxRetryError(None, "/internal/x", reason=cause))


def test_call_service_alternates_and_sends_the_service_name_as_host(consul, monkeypatch):
    get = Recorder()
    monkeypatch.setattr(calls.requests, "get", get)
    for _ in range(4):
        calls.call_service("workers", "/internal/x")
    assert [url for url, _ in get.sent] == [f"{A}/internal/x", f"{B}/internal/x"] * 2
    assert {headers["Host"] for _, headers in get.sent} == {"workers"}
    assert all(headers["X-Service-Token"] for _, headers in get.sent)


def test_without_consul_no_host_header_is_added(settings, monkeypatch):
    settings.CONSUL_HOST = ""
    get = Recorder()
    monkeypatch.setattr(calls.requests, "get", get)
    calls.call_service("workers", "/internal/x")
    assert "Host" not in get.sent[0][1]


def test_an_instance_that_refuses_the_connection_passes_the_call_to_the_next(consul, monkeypatch):
    get = Recorder(failures={A: refused()})
    monkeypatch.setattr(calls.requests, "get", get)

    answers = [calls.call_service("workers", "/internal/x") for _ in range(4)]

    assert answers == [{"ok": True}] * 4  # no call failed
    # A was tried once, then dropped: every other call went to B.
    assert [url for url, _ in get.sent] == [f"{A}/internal/x"] + [f"{B}/internal/x"] * 4


def test_a_post_that_could_not_connect_goes_to_the_next_instance_once(consul, monkeypatch):
    post = Recorder(failures={A: refused()})
    monkeypatch.setattr(calls.requests, "post", post)
    assert calls.post_service("workers", "/internal/x", {"a": 1}) == {"ok": True}
    assert [url for url, _ in post.sent] == [f"{A}/internal/x", f"{B}/internal/x"]


@pytest.mark.parametrize(
    "error", [requests.ReadTimeout("slow"), requests.ConnectionError("reset by peer")]
)
def test_a_request_that_may_have_arrived_is_never_sent_again(consul, monkeypatch, error):
    """A read timeout or a broken answer: the instance may have done the work. No retry."""
    post = Recorder(failures={A: error})
    monkeypatch.setattr(calls.requests, "post", post)
    with pytest.raises(ServiceUnavailable):
        calls.post_service("workers", "/internal/x", {"a": 1})
    assert len(post.sent) == 1


def test_every_instance_refusing_gives_503_with_the_message(consul, monkeypatch):
    get = Recorder(failures={A: refused(), B: refused()})
    monkeypatch.setattr(calls.requests, "get", get)
    with pytest.raises(ServiceUnavailable) as raised:
        calls.call_service("workers", "/internal/x")
    assert raised.value.message == MESSAGE
    assert sorted(url for url, _ in get.sent) == [f"{A}/internal/x", f"{B}/internal/x"]


def test_a_view_answers_503_with_the_message_when_nothing_passes(consul, api_client):
    consul.urls = []
    answer = api_client.get("/call-workers")
    assert answer.status_code == 503
    assert answer.json() == {"message": MESSAGE}


# ---------------------------------------------------------------- real sockets
class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - the name http.server asks for
        body = json.dumps({"host": self.headers["Host"]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def live_instance():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def test_with_a_real_stopped_instance_the_calls_go_to_the_other(live_instance, monkeypatch):
    stopped = "http://127.0.0.1:9"  # nothing listens there: a real "connection refused"
    monkeypatch.setattr(discovery, "ask_consul", FakeConsul(stopped, live_instance))

    answers = [calls.call_service("workers", "/internal/x") for _ in range(3)]

    assert answers == [{"host": "workers"}] * 3  # all answered, with Host: workers


def test_the_real_errors_are_classified_right():
    with pytest.raises(requests.RequestException) as refused_error:
        requests.get("http://127.0.0.1:9/", timeout=(1, 1))
    assert calls._never_sent(refused_error.value)
    with pytest.raises(requests.RequestException) as unknown_name:
        requests.get("http://no-such-host.invalid/", timeout=(1, 1))
    assert calls._never_sent(unknown_name.value)
    assert not calls._never_sent(requests.ReadTimeout("sent, then too slow"))
    assert not calls._never_sent(requests.ConnectionError("Connection reset by peer"))
