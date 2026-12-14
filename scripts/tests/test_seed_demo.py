import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import seed_demo


def test_the_photos_are_real_png_images():
    data = seed_demo.png((192, 57, 43))
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    image_module = pytest.importorskip("PIL.Image")  # Pillow is in every service's requirements
    image = image_module.open(io.BytesIO(data))
    image.verify()
    assert image.size == (400, 300) and image.format == "PNG"


def test_a_post_gets_three_different_photos():
    files = seed_demo.photos("plumber")
    assert [name for name, *_ in files] == ["photos"] * 3
    assert len({content for *_, content in files}) == 3


def test_the_multipart_body_carries_the_fields_and_the_files():
    body, content_type = seed_demo.multipart(
        {"title": "Plumber work"}, [("photos", "a.png", b"PNGDATA")]
    )
    boundary = content_type.split("boundary=")[1]
    assert content_type.startswith("multipart/form-data; boundary=")
    assert body.count(f"--{boundary}".encode()) == 3  # two parts and the end
    assert b'name="title"\r\n\r\nPlumber work\r\n' in body
    assert b'name="photos"; filename="a.png"' in body and b"PNGDATA" in body


def test_the_plan_reaches_every_state():
    names = {name for name, _ in seed_demo.CLIENTS} | {w[0] for w in seed_demo.WORKERS}
    plans = [plan for *_, plan in seed_demo.REQUESTS]
    for client, trade, _, _, plan in seed_demo.REQUESTS:
        assert client in names and trade in {w[2] for w in seed_demo.WORKERS}
        assert set(plan.get("workers", [])) <= names
    assert len(seed_demo.REQUESTS) == 7
    assert sum(1 for p in plans if not p) == 1  # open, nobody applied
    assert sum(1 for p in plans if len(p.get("workers", [])) == 2 and not p.get("hire")) == 1
    assert sum(1 for p in plans if p.get("hire") and not p.get("review")) == 1  # confirmed
    assert sum(1 for p in plans if p.get("review")) == 3  # completed and reviewed
    assert sum(1 for p in plans if p.get("pending")) == 1  # waiting for the staff


def test_the_reviews_give_the_scores_of_the_test_sheet():
    ratings = {}
    for *_, plan in seed_demo.REQUESTS:
        if plan.get("review"):
            ratings.setdefault(plan["workers"][0], []).append(plan["review"][0])
    assert {name: sum(r) / len(r) for name, r in ratings.items()} == {
        "Karim Mansouri": 4.5,
        "Samir Ouali": 3.0,
    }


def test_the_accounts_are_those_of_the_test_sheet():
    assert seed_demo.PASSWORD == "Demo-Pass-2026"
    assert seed_demo.STAFF == ("Demo Staff", "0555100000")
    assert ("Karim Mansouri", "0555100011") in [(w[0], w[1]) for w in seed_demo.WORKERS]


class _Answer:
    def __init__(self, body: bytes):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _too_many(retry_after):
    import email.message
    import urllib.error

    headers = email.message.Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    return urllib.error.HTTPError(
        "http://x/api/v1/auth/login", 429, "Too Many", headers, io.BytesIO()
    )


def test_a_rate_limited_login_waits_and_tries_again(monkeypatch):
    answers = [_too_many("7"), _too_many(None), _Answer(b'{"access": "token"}')]
    waits = []

    def urlopen(request, timeout):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(seed_demo.urllib.request, "urlopen", urlopen)
    api = seed_demo.Api("http://x/api/v1", sleep=waits.append)

    assert api.call("POST", "auth/login", data={"identifier": "1"}) == {"access": "token"}
    assert waits == [7.0, 12.0]  # the Retry-After of Traefik, then 12 s when it has none


def test_a_login_still_rate_limited_after_every_try_fails(monkeypatch):
    def urlopen(request, timeout):
        raise _too_many("1")

    monkeypatch.setattr(seed_demo.urllib.request, "urlopen", urlopen)
    api = seed_demo.Api("http://x/api/v1", sleep=lambda seconds: None)

    with pytest.raises(seed_demo.ApiError) as error:
        api.call("POST", "auth/login", data={})
    assert error.value.status == 429
