"""M7.2: the parts of scripts/smoke.py that need no running stack.

A fake API stands in for Traefik: it answers like the real services, and a test can make
one route fail to see that the script stops at the right step.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import smoke
from seed_demo import ApiError

PHOTO = "/api/v1/photos/post/MQ:1xdFEP:abc"
REQUEST_PHOTO = "/api/v1/photos/request/MQ:1xdFEP:def"


class FakeApi:
    """Answers the routes the smoke script calls, from a small in-memory state."""

    def __init__(self, fail: str | None = None, notifications: bool = True, score: bool = True):
        self.fail, self.notifications, self.score = fail, notifications, score
        self.users: dict[str, dict] = {}
        self.events: list[dict] = []

    def call(self, method, path, token=None, data=None, files=None):
        if self.fail and path.startswith(self.fail):
            raise ApiError(503, method, path, "the service is down")
        if path == "auth/register":
            self.users[data["phone"]] = {"id": len(self.users) + 10, "roles": [data["role"]]}
            return {"access": f"token-{data['phone']}", "refresh": "r", "user": {}}
        if path == "auth/login":
            return {"access": f"token-{data['identifier']}"}
        if path == "me":
            phone = token.removeprefix("token-")
            return self.users.get(phone, {"id": 1, "roles": ["staff"]})
        if path == "trades":
            return [{"id": 1, "name": "Carpenter"}, {"id": 5, "name": "Plumber"}]
        if path == "workers/me/profile":
            return {"id": 7}
        if path == "workers/me/posts":
            return {
                "id": 3,
                "moderation_status": "pending",
                "photos": [{"image": PHOTO}] * len(files),
            }
        if path == "requests":
            return {"id": 9, "moderation_status": "pending"}
        if path == "requests/9":
            return {"id": 9, "moderation_status": "approved", "photos": [{"image": REQUEST_PHOTO}]}
        if path.endswith("/confirm/21"):
            self.events.append({"kind": "application.created", "who": "client"})
            self.events.append({"kind": "application.confirmed", "who": "worker"})
        if path == "requests/9/complete":
            self.events.append({"kind": "request.completed", "who": "worker"})
        if path == "workers/7":
            reviewed = self.score and any(e["kind"] == "review" for e in self.events)
            return {"score": 4.0 if reviewed else None, "review_count": 1 if reviewed else 0}
        if path == "requests/9/review":
            self.events.append({"kind": "review"})
        return {}

    def items(self, path, token):
        if self.fail and path.startswith(self.fail):
            raise ApiError(503, "GET", path, "the service is down")
        worker = next(phone for phone, u in self.users.items() if "worker" in u["roles"])
        if path == "workers/me/posts":
            return [{"id": 3, "moderation_status": "approved"}]
        if path == "requests/nearby":
            return [{"id": 9}]
        if path == "requests/9/applications":
            portfolio = [{"photos": [{"image": PHOTO}] * 3}]
            return [
                {
                    "application_id": 21,
                    "worker_user_id": self.users[worker]["id"],
                    "phone": worker,
                    "portfolio": portfolio,
                }
            ]
        if path == "notifications":
            if not self.notifications:
                return []
            role = "worker" if token == f"token-{worker}" else "client"
            return [
                {"kind": e["kind"], "data": {"request_id": 9}}
                for e in self.events
                if e.get("who") == role
            ]
        return []


def make_smoke(monkeypatch, api: FakeApi, quick: bool = False) -> smoke.Smoke:
    monkeypatch.setattr(smoke, "POLL_SECONDS", 0)
    monkeypatch.setattr(smoke.time, "sleep", lambda seconds: None)
    runner = smoke.Smoke("http://localhost/", "0555100000", "pw", quick)
    runner.api = api

    def fetch(link):
        if link in (PHOTO, REQUEST_PHOTO):
            return 200, "image/png"
        return 404, "application/json"

    monkeypatch.setattr(runner, "fetch", fetch)
    return runner


def test_the_whole_story_passes(monkeypatch):
    runner = make_smoke(monkeypatch, FakeApi())
    assert runner.run()
    assert [result for _, result, _, _ in runner.results] == ["PASS"] * 19


def test_quick_skips_the_four_polling_steps(monkeypatch):
    runner = make_smoke(monkeypatch, FakeApi(notifications=False, score=False), quick=True)
    assert runner.run()
    skipped = [title for title, result, _, _ in runner.results if result == "SKIP"]
    assert len(skipped) == 4
    assert "The worker's score changes" in skipped


def test_it_stops_at_the_first_failure(monkeypatch):
    runner = make_smoke(monkeypatch, FakeApi(fail="requests/nearby"))
    assert not runner.run()
    title, result, _, note = runner.results[-1]
    assert (title, result) == ("The worker sees it nearby", "FAIL")
    assert "503" in note
    assert len(runner.results) == 9  # nothing after the failed step


def test_a_missing_notification_fails_after_the_wait(monkeypatch):
    runner = make_smoke(monkeypatch, FakeApi(notifications=False))
    assert not runner.run()
    title, result, _, note = runner.results[-1]
    assert (title, result) == ("The client's notification", "FAIL")
    assert "nothing after" in note


def test_a_score_that_does_not_change_fails(monkeypatch):
    runner = make_smoke(monkeypatch, FakeApi(score=False))
    assert not runner.run()
    assert runner.results[-1][:2] == ("The worker's score changes", "FAIL")


def test_main_exits_with_1_on_a_failure_and_prints_the_table(monkeypatch, capsys):
    monkeypatch.setattr(smoke, "Api", lambda base: FakeApi(fail="auth/register"))
    assert smoke.main(["--base", "http://localhost"]) == 1
    out = capsys.readouterr().out
    assert "FAIL  Register a client and a worker" in out
    assert "stopped at the first failure" in out


@pytest.mark.parametrize("link", ["/api/v1/photos/post/abc", "http://s1/api/v1/photos/post/x"])
def test_fetch_builds_the_full_address(monkeypatch, link):
    seen = []

    class Answer:
        status, headers = 200, {"Content-Type": "image/png"}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b""

    def urlopen(url, timeout):
        seen.append(url)
        return Answer()

    monkeypatch.setattr(smoke.urllib.request, "urlopen", urlopen)
    runner = smoke.Smoke("http://s1/", "p", "pw", False)
    assert runner.fetch(link) == (200, "image/png")
    assert seen[0].startswith("http://s1/api/v1/photos/post/")
