"""Internal endpoints of workers (M1.2): only another service with the shared token gets in."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.workers import selectors, services
from apps.workers.models import Trade
from apps.workers.tests.test_services import (
    create_post_for,
    create_profile_for,
    make_staff,
    make_user,
)

TOKEN = "test-internal-token"

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def internal_token(settings):
    settings.INTERNAL_SERVICE_TOKEN = TOKEN


@pytest.fixture
def media_root(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


def call(api_client, url, **params):
    return api_client.get(url, params, HTTP_X_SERVICE_TOKEN=TOKEN)


@pytest.fixture
def worker():
    user = make_user(phone="0555000001")
    create_profile_for(user)
    return user


ALL_URLS = [
    "/internal/trades/exists?ids=1",
    "/internal/workers/1/can-apply?trade_id=1",
    "/internal/workers/1/search-area",
    "/internal/workers/profiles?ids=1",
    "/internal/workers/profiles/1/user",
]


# ---- the door ----
@pytest.mark.parametrize("url", ALL_URLS)
def test_no_token_is_refused(api_client, url):
    assert api_client.get(url).status_code == 403


@pytest.mark.parametrize("url", ALL_URLS)
def test_wrong_token_is_refused(api_client, url):
    assert api_client.get(url, HTTP_X_SERVICE_TOKEN="wrong").status_code == 403


def test_internal_views_are_not_in_the_public_schema(api_client):
    paths = api_client.get("/api/schema/", {"format": "json"}).json()["paths"]
    assert not any(path.startswith("/internal/") for path in paths)


# ---- trades/exists ----
def test_trades_exists_returns_only_the_known_ids(api_client):
    plumber = Trade.objects.get(name="Plumber").id
    r = call(api_client, "/internal/trades/exists", ids=f"{plumber},999999")
    assert r.status_code == 200
    assert r.json() == {"existing": [plumber]}


def test_trades_exists_with_no_ids_is_empty(api_client):
    assert call(api_client, "/internal/trades/exists").json() == {"existing": []}


@pytest.mark.parametrize("ids", ["1,abc", "0", "-1", "99999999999999999999"])
def test_trades_exists_rejects_bad_ids(api_client, ids):
    r = call(api_client, "/internal/trades/exists", ids=ids)
    assert r.status_code == 400
    assert "message" in r.json()


# ---- can-apply ----
def test_can_apply_to_own_trade_only(api_client, worker):
    plumber = Trade.objects.get(name="Plumber").id
    other = Trade.objects.exclude(id=plumber).first().id
    url = f"/internal/workers/{worker.id}/can-apply"
    assert call(api_client, url, trade_id=plumber).json() == {"allowed": True}
    assert call(api_client, url, trade_id=other).json() == {"allowed": False}


def test_can_apply_without_a_profile_is_false(api_client):
    plumber = Trade.objects.get(name="Plumber").id
    r = call(api_client, "/internal/workers/999999/can-apply", trade_id=plumber)
    assert r.json() == {"allowed": False}


@pytest.mark.parametrize("trade_id", [None, "abc", "0"])
def test_can_apply_needs_a_valid_trade_id(api_client, worker, trade_id):
    params = {} if trade_id is None else {"trade_id": trade_id}
    r = call(api_client, f"/internal/workers/{worker.id}/can-apply", **params)
    assert r.status_code == 400
    assert "message" in r.json()


# ---- search-area ----
def test_search_area_of_a_worker(api_client, worker):
    r = call(api_client, f"/internal/workers/{worker.id}/search-area")
    assert r.status_code == 200
    assert r.json() == {
        "trade_ids": [Trade.objects.get(name="Plumber").id],
        "latitude": "36.753800",
        "longitude": "3.058900",
        "radius_km": "15",
    }


def test_search_area_without_a_profile_is_404(api_client):
    r = call(api_client, "/internal/workers/999999/search-area")
    assert r.status_code == 404
    assert "message" in r.json()


# ---- profiles?ids= ----
def test_profiles_return_only_approved_posts_and_no_contact_data(api_client, worker, media_root):
    staff = make_staff()
    approved = create_post_for(worker, title="Approved")
    create_post_for(worker, title="Still pending")
    services.approve_post(post_id=approved.id, staff_user_id=staff.id, roles=["staff"])

    r = call(api_client, "/internal/workers/profiles", ids=f"{worker.id},999999")
    assert r.status_code == 200
    [item] = r.json()  # the unknown id is left out
    assert set(item) == {
        "user_id",
        "profile_id",
        "bio",
        "trades",
        "portfolio",
        "score",
        "review_count",
    }  # no full_name and no phone: jobs gets them from /internal/users
    assert item["user_id"] == worker.id
    assert item["trades"] == ["Plumber"]
    assert [post["title"] for post in item["portfolio"]] == ["Approved"]
    photos = item["portfolio"][0]["photos"]
    assert len(photos) == 3
    assert all(photo["image_url"] for photo in photos)


def test_profiles_do_not_show_a_deleted_post(api_client, worker, media_root):
    staff = make_staff()
    post = create_post_for(worker, title="Approved")
    services.approve_post(post_id=post.id, staff_user_id=staff.id, roles=["staff"])

    services.delete_post(user_id=worker.id, post_id=post.id)

    [item] = call(api_client, "/internal/workers/profiles", ids=worker.id).json()
    assert item["portfolio"] == []


def test_profiles_score_is_null_without_reviews_then_rounded(api_client, worker):
    url = "/internal/workers/profiles"
    [item] = call(api_client, url, ids=worker.id).json()
    assert item["score"] is None
    assert item["review_count"] == 0

    services.update_score(user_id=worker.id, rating=5)
    services.update_score(user_id=worker.id, rating=4)
    services.update_score(user_id=worker.id, rating=4)
    [item] = call(api_client, url, ids=worker.id).json()
    assert item["score"] == 4.33
    assert item["review_count"] == 3


def test_profiles_use_the_same_number_of_queries_for_many_workers(api_client, media_root):
    staff = make_staff()

    def add_worker(phone):
        user = make_user(phone=phone)
        create_profile_for(user)
        post = create_post_for(user)
        services.approve_post(post_id=post.id, staff_user_id=staff.id, roles=["staff"])
        return user.id

    one = [add_worker("0555000011")]
    with CaptureQueriesContext(connection) as few:
        call(api_client, "/internal/workers/profiles", ids=",".join(map(str, one)))
    many = one + [add_worker(f"05550000{n}") for n in range(20, 24)]
    with CaptureQueriesContext(connection) as lots:
        r = call(api_client, "/internal/workers/profiles", ids=",".join(map(str, many)))
    assert len(r.json()) == 5
    assert len(lots) == len(few)  # no query per worker


def test_profiles_with_no_ids_is_empty(api_client):
    assert call(api_client, "/internal/workers/profiles").json() == []


def test_profiles_reject_bad_ids(api_client):
    r = call(api_client, "/internal/workers/profiles", ids="1,abc")
    assert r.status_code == 400
    assert "message" in r.json()


# ---- profiles/{profile_id}/user ----
def test_profile_user_gives_the_user_id(api_client, worker):
    profile_id = selectors.get_profile(user_id=worker.id).id
    r = call(api_client, f"/internal/workers/profiles/{profile_id}/user")
    assert r.status_code == 200
    assert r.json() == {"user_id": worker.id}


def test_profile_user_of_an_unknown_profile_is_404(api_client):
    r = call(api_client, "/internal/workers/profiles/999999/user")
    assert r.status_code == 404
    assert "message" in r.json()
