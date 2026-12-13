"""M3.2 (A3.2): the workers endpoints never show a phone number, and the exact base position
of a worker only to that worker (FC2). Every endpoint needs a token.
"""

import json

import pytest
from rest_framework.test import APIClient

from tests.helpers import LATITUDE, LONGITUDE, actor, make_post, make_profile, staff_actor

pytestmark = pytest.mark.django_db


@pytest.fixture
def world():
    staff = staff_actor()
    karim = actor("worker", "0555100011", "Karim Mansouri")
    profile = make_profile(karim)
    post = make_post(karim)
    staff.post(f"/api/v1/staff/posts/{post['id']}/approve")
    make_post(karim, title="Waiting")  # one post still waits for the staff
    client = actor("client", "0555100001", "Amine Benali")
    other = actor("worker", "0555100012", "Yacine Boudiaf")
    return {"staff": staff, "karim": karim, "client": client, "other": other, "id": profile["id"]}


def urls(profile_id: int) -> list[str]:
    return [
        "/api/v1/trades",
        "/api/v1/workers/me/profile",
        "/api/v1/workers/me/posts",
        "/api/v1/workers?trade=5&lat=36.75&lng=3.05&radius_km=50",
        f"/api/v1/workers/{profile_id}",
        f"/api/v1/workers/{profile_id}/posts",
        "/api/v1/staff/posts",
    ]


def answers(client, profile_id) -> dict[str, str]:
    found = {}
    for url in urls(profile_id):
        response = client.get(url)
        if response.status_code == 200:
            found[url] = json.dumps(response.json())
    return found


def test_anonymous_users_get_401_everywhere(world):
    for url in urls(world["id"]):
        assert APIClient().get(url).status_code == 401, url


def test_no_phone_number_anywhere(world):
    for who in ("staff", "karim", "client", "other"):
        for url, text in answers(world[who], world["id"]).items():
            for phone in ("0555100011", "0555100001", "0555100012", "0555000099"):
                assert phone not in text, f"{who} sees {phone} in {url}"


def test_the_exact_base_position_is_shown_only_to_its_worker(world):
    own = answers(world["karim"], world["id"])["/api/v1/workers/me/profile"]
    assert LATITUDE in own and LONGITUDE in own
    for who in ("staff", "client", "other"):
        for url, text in answers(world[who], world["id"]).items():
            assert LATITUDE not in text and LONGITUDE not in text, f"{who} sees it in {url}"
