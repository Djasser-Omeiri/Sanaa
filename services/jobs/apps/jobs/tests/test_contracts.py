"""M3.5, consumer side: each client function of jobs reads the answer of its contract.

An example answer of each schema (libs/sanaa_common/sanaa_common/contracts/) is played by
`responses` behind the real calls layer, and the function must give back the expected plain
data. The provider tests of auth and workers validate their real answers against the same
schemas, so a renamed field fails on both sides. The fakes that the other jobs tests use must
follow the contracts too (last tests).
"""

import json
import re
from decimal import Decimal

import pytest
import responses
from sanaa_common import contracts

from apps.jobs import clients

WORKERS = "http://workers.test:8002"
AUTH = "http://auth.test:8001"


@pytest.fixture
def http(fake_services, monkeypatch, settings):
    """The real calls layer (the fakes undone), with `responses` playing auth and workers."""
    monkeypatch.undo()
    settings.SERVICE_URLS = {"auth": AUTH, "workers": WORKERS}
    with responses.RequestsMock() as mock:
        yield mock


def answer(http, method, url, name, index=0):
    """Register the example `index` of the contract `name` as the answer of url."""
    data = contracts.examples(name)[index]
    contracts.validate(name, data)
    http.add(method, re.compile(re.escape(url) + r"(\?.*)?$"), json=data)
    return data


# ---- auth ----
def test_get_users(http):
    example = answer(http, responses.GET, f"{AUTH}/internal/users", "users")
    users = clients.get_users(user_ids=[row["id"] for row in example])
    assert users == {
        row["id"]: clients.UserSummary(id=row["id"], full_name=row["full_name"], phone=row["phone"])
        for row in example
    }


def test_get_user(http):
    example = answer(http, responses.GET, f"{AUTH}/internal/users", "users")
    first = example[0]
    assert clients.get_user(user_id=first["id"]) == clients.UserSummary(
        id=first["id"], full_name=first["full_name"], phone=first["phone"]
    )


# ---- workers ----
def test_existing_trade_ids(http):
    example = answer(http, responses.GET, f"{WORKERS}/internal/trades/exists", "trades_exists")
    assert clients.existing_trade_ids(trade_ids=[2, 5, 9]) == set(example["existing"])


@pytest.mark.parametrize("index", [0, 1])
def test_can_apply_to_trade(http, index):
    example = answer(
        http, responses.GET, f"{WORKERS}/internal/workers/3/can-apply", "can_apply", index
    )
    assert clients.can_apply_to_trade(user_id=3, trade_id=5) is example["allowed"]


def test_get_search_area_gives_decimals(http):
    example = answer(
        http, responses.GET, f"{WORKERS}/internal/workers/3/search-area", "search_area"
    )
    area = clients.get_search_area(user_id=3)
    assert area == {
        "trade_ids": tuple(example["trade_ids"]),
        "latitude": Decimal(example["latitude"]),
        "longitude": Decimal(example["longitude"]),
        "radius_km": int(example["radius_km"]),
    }
    assert isinstance(area["latitude"], Decimal)  # never a float: no precision lost


def test_get_profiles(http):
    example = answer(http, responses.GET, f"{WORKERS}/internal/workers/profiles", "profiles")
    profiles = clients.get_profiles(user_ids=[row["user_id"] for row in example])
    assert set(profiles) == {row["user_id"] for row in example}
    for row in example:
        profile = profiles[row["user_id"]]
        assert isinstance(profile, clients.WorkerProfileSummary)
        assert (profile.profile_id, profile.bio, profile.trades) == (
            row["profile_id"],
            row["bio"],
            row["trades"],
        )
        assert (profile.score, profile.review_count) == (row["score"], row["review_count"])
        assert [post.title for post in profile.portfolio] == [p["title"] for p in row["portfolio"]]
        # jobs passes on the signed links of workers, it never signs them itself (M3.3)
        links = [photo.image_url for post in profile.portfolio for photo in post.photos]
        assert links == [ph["image_url"] for p in row["portfolio"] for ph in p["photos"]]


def test_get_user_id_for_profile(http):
    example = answer(
        http, responses.GET, f"{WORKERS}/internal/workers/profiles/1/user", "profile_user"
    )
    assert clients.get_user_id_for_profile(profile_id=1) == example["user_id"]


def test_update_worker_score_sends_the_contract_body(http):
    answer(http, responses.POST, f"{WORKERS}/internal/workers/3/score-update", "score_update")
    clients.update_worker_score(user_id=3, rating=4)
    sent = json.loads(http.calls[0].request.body)
    contracts.validate("score_update_request", sent)
    assert sent == {"rating": 4}


# ---- the fakes of the other tests follow the contracts too ----
def test_the_fake_workers_answers_follow_the_contracts(trade_id):
    from tests import fake_auth, fake_workers

    worker = fake_auth.register_user(full_name="Karim", role="worker", phone="0555000003").user
    profile = fake_workers.create_profile(
        user_id=worker.id,
        trade_ids=[trade_id],
        base_latitude=Decimal("36.753800"),
        base_longitude=Decimal("3.058900"),
        search_radius_km=20,
    )
    post = fake_workers.create_post(user_id=worker.id, title="Pipes", description="Done.")
    fake_workers.approve_post(post_id=post.id)

    contracts.validate("trades_exists", fake_workers.get("/internal/trades/exists", {"ids": "1,9"}))
    can_apply = fake_workers.get(f"/internal/workers/{worker.id}/can-apply", {"trade_id": trade_id})
    contracts.validate("can_apply", can_apply)
    area = fake_workers.get(f"/internal/workers/{worker.id}/search-area")
    contracts.validate("search_area", area)
    profiles = fake_workers.get("/internal/workers/profiles", {"ids": str(worker.id)})
    contracts.validate("profiles", profiles)
    owner = fake_workers.get(f"/internal/workers/profiles/{profile.id}/user")
    contracts.validate("profile_user", owner)
    score = fake_workers.post(f"/internal/workers/{worker.id}/score-update", {"rating": 5})
    contracts.validate("score_update", score)
    contracts.validate("users", fake_auth.internal_users([worker.id]))
