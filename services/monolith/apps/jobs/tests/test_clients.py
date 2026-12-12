"""M1.3: jobs/clients.py is the only door to accounts and workers, and returns plain data."""

from decimal import Decimal

import pytest

from apps.jobs import clients, services
from apps.workers import selectors as worker_selectors

# fixture: approved_worker gets one approved post (3 photos) and one pending post
from .test_applicants import portfolio  # noqa: F401

pytestmark = pytest.mark.django_db


def test_get_users_returns_plain_summaries_and_skips_unknown_ids(client_auth, worker_auth):
    users = clients.get_users(user_ids=[worker_auth.user.id, client_auth.user.id, 999_999])

    assert set(users) == {client_auth.user.id, worker_auth.user.id}
    worker = users[worker_auth.user.id]
    assert isinstance(worker, clients.UserSummary)
    assert worker == clients.UserSummary(
        id=worker_auth.user.id, full_name="Test worker", phone="0555000003"
    )


def test_get_users_with_no_ids_is_empty():
    assert clients.get_users(user_ids=[]) == {}


def test_get_user_of_an_unknown_id_is_none():
    assert clients.get_user(user_id=999_999) is None


def test_get_profiles_returns_plain_profiles_with_approved_posts_only(
    approved_worker, client_auth, portfolio  # noqa: F811
):
    profiles = clients.get_profiles(user_ids=[approved_worker.user.id, client_auth.user.id])

    assert list(profiles) == [approved_worker.user.id]  # the client has no worker profile
    profile = profiles[approved_worker.user.id]
    assert isinstance(profile, clients.WorkerProfileSummary)
    assert profile.profile_id == worker_selectors.get_profile(user_id=approved_worker.user.id).id
    assert profile.trades and all(isinstance(name, str) for name in profile.trades)
    assert profile.score is None and profile.review_count == 0  # no review yet
    assert [post.title for post in profile.portfolio] == ["New bathroom"]  # not the pending one
    post = profile.portfolio[0]
    assert isinstance(post, clients.PortfolioPost)
    assert len(post.photos) == 3
    assert all(isinstance(photo.image_url, str) for photo in post.photos)


def test_search_area_is_plain_data_or_none(approved_worker, client_auth, trade_id):
    area = clients.get_search_area(user_id=approved_worker.user.id)
    assert area == {
        "trade_ids": (trade_id,),
        "latitude": Decimal("36.700000"),
        "longitude": Decimal("3.200000"),
        "radius_km": 20,
    }
    assert clients.get_search_area(user_id=client_auth.user.id) is None


def test_trades_and_can_apply(approved_worker, trade_id, other_trade_id):
    assert clients.existing_trade_ids(trade_ids=[trade_id, 999_999]) == {trade_id}
    assert clients.can_apply_to_trade(user_id=approved_worker.user.id, trade_id=trade_id) is True
    assert (
        clients.can_apply_to_trade(user_id=approved_worker.user.id, trade_id=other_trade_id)
        is False
    )


def test_get_user_id_for_profile(approved_worker):
    profile_id = worker_selectors.get_profile(user_id=approved_worker.user.id).id
    assert clients.get_user_id_for_profile(profile_id=profile_id) == approved_worker.user.id
    assert clients.get_user_id_for_profile(profile_id=999_999) is None


# ---- list_applicants asks once, whatever the number of applicants ----
@pytest.mark.parametrize("number_of_applicants", [0, 1, 3])
def test_applicants_list_makes_one_call_to_users_and_one_to_profiles(
    monkeypatch, open_request, client_auth, trade_id, number_of_applicants
):
    from apps.accounts import services as account_services
    from apps.workers import services as worker_services

    for index in range(number_of_applicants):
        auth = account_services.register_user(
            full_name=f"Worker {index}",
            password="Str0ng-Pass-2026",
            role="worker",
            phone=f"05550001{index:02d}",
        )
        worker_services.create_profile(
            roles=["worker"],
            user_id=auth.user.id,
            base_latitude=Decimal("36.7"),
            base_longitude=Decimal("3.2"),
            search_radius_km=10,
            trade_ids=[trade_id],
        )
        services.apply_to_request(request_id=open_request.id, worker_user_id=auth.user.id)

    calls = {"get_users": 0, "get_profiles": 0}
    real_get_users, real_get_profiles = clients.get_users, clients.get_profiles

    def counting_get_users(**kwargs):
        calls["get_users"] += 1
        return real_get_users(**kwargs)

    def counting_get_profiles(**kwargs):
        calls["get_profiles"] += 1
        return real_get_profiles(**kwargs)

    monkeypatch.setattr(clients, "get_users", counting_get_users)
    monkeypatch.setattr(clients, "get_profiles", counting_get_profiles)

    applicants = services.list_applicants(
        request_id=open_request.id, client_user_id=client_auth.user.id
    )

    assert len(applicants) == number_of_applicants
    assert calls == {"get_users": 1, "get_profiles": 1}
