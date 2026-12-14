"""M5.5: scripts/check_proxy.py reads the answers of the proxy correctly (no network here)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import check_proxy

BASE = "http://proxy"
ORIGIN = "http://localhost:5173"


def fake_proxy(monkeypatch, *, cors_for=(ORIGIN,), headers=True, internal=404, limit_after=5):
    """A fake Traefik: CORS for some origins, headers, /internal and the login limit."""
    logins = []

    def request(method, url, headers_in=None, data=None):  # same order as check_proxy.request
        sent = headers_in or {}
        answer = {}
        if headers:
            answer |= {"X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin"}
        if method == "OPTIONS":
            origin = sent.get("Origin")
            if origin in cors_for:
                answer["Access-Control-Allow-Origin"] = origin
            return 200, answer
        if url.startswith(f"{BASE}/internal/"):
            return internal, answer
        if url.endswith("/auth/login"):
            logins.append(1)
            return (429 if len(logins) > limit_after else 401), answer
        return 200, answer

    monkeypatch.setattr(check_proxy, "request", request)


def test_every_rule_passes_on_a_proxy_that_follows_them(monkeypatch, capsys):
    fake_proxy(monkeypatch)
    assert check_proxy.run(BASE, ORIGIN) is True
    assert capsys.readouterr().out.count("PASS") == 5


def test_a_proxy_that_allows_every_origin_fails(monkeypatch):
    fake_proxy(monkeypatch, cors_for=(ORIGIN, check_proxy.OTHER_ORIGIN))
    assert check_proxy.check_cors_refused(BASE)[0] is False


def test_missing_security_headers_fail(monkeypatch):
    fake_proxy(monkeypatch, headers=False)
    assert check_proxy.check_security_headers(BASE)[0] is False


def test_an_open_internal_path_fails(monkeypatch):
    fake_proxy(monkeypatch, internal=403)
    assert check_proxy.check_internal_closed(BASE)[0] is False


def test_no_rate_limit_fails(monkeypatch):
    fake_proxy(monkeypatch, limit_after=100)
    assert check_proxy.check_login_rate_limit(BASE)[0] is False


def test_a_limit_hit_too_early_fails(monkeypatch):
    fake_proxy(monkeypatch, limit_after=2)
    assert check_proxy.check_login_rate_limit(BASE)[0] is False
