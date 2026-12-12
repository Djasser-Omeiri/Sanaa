from decimal import Decimal

import pytest
from django.urls import reverse

from apps.accounts import services as account_services
from apps.jobs import selectors as job_selectors
from apps.jobs import services as job_services
from apps.jobs.tests.factories import approve
from apps.reviews import services as review_services
from apps.reviews.models import Review
from apps.workers import selectors as worker_selectors
from apps.workers import services as worker_services

PASSWORD = "Str0ng-Pass-2026"

pytestmark = pytest.mark.django_db


def make_user(*, role: str, phone: str):
    return account_services.register_user(
        full_name=f"{role.title()} User", password=PASSWORD, role=role, phone=phone
    ).user


def login(api_client, user):
    access, _ = account_services.issue_tokens(user=user)
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")


def plumber_trade_id() -> int:
    return worker_selectors.list_trades().get(name="Plumber").id


def make_worker(*, phone: str):
    worker = make_user(role="worker", phone=phone)
    worker_services.create_profile(
        roles=["worker"],
        user_id=worker.id,
        bio="I repair pipes.",
        base_latitude=Decimal("36.753800"),
        base_longitude=Decimal("3.058900"),
        search_radius_km=15,
        trade_ids=[plumber_trade_id()],
    )
    return worker


def make_request_for(client, worker, *, status: str = "completed"):
    job_request = job_services.create_request(
        client_user_id=client.id,
        trade_id=plumber_trade_id(),
        description="Leaking kitchen sink.",
        latitude=Decimal("36.753800"),
        longitude=Decimal("3.058900"),
        general_area="Bab Ezzouar",
    )
    approve(job_request)  # request moderation: workers only apply to approved requests
    if status == "open":
        return job_request

    job_services.apply_to_request(request_id=job_request.id, worker_user_id=worker.id)
    application = job_selectors.get_application(request_id=job_request.id, worker_user_id=worker.id)
    job_services.confirm_worker(
        request_id=job_request.id,
        application_id=application.id,
        client_user_id=client.id,
    )
    if status == "worker_confirmed":
        return job_request

    job_services.complete_request(request_id=job_request.id, client_user_id=client.id)
    return job_request


def test_owner_can_create_a_review(api_client):
    client = make_user(role="client", phone="0555000001")
    worker = make_worker(phone="0555000002")
    job_request = make_request_for(client, worker)
    login(api_client, client)

    response = api_client.post(
        reverse("request-review", args=[job_request.id]),
        {"rating": 4, "comment": "  Great work.  "},
        format="json",
    )

    assert response.status_code == 201
    assert response.data["request_id"] == job_request.id
    assert response.data["client_user_id"] == client.id
    assert response.data["worker_user_id"] == worker.id
    assert response.data["rating"] == 4
    assert response.data["comment"] == "Great work."
    profile = worker_selectors.get_profile(user_id=worker.id)
    assert profile.score == 4
    assert profile.review_count == 1


def test_create_review_is_owner_only(api_client):
    client = make_user(role="client", phone="0555000001")
    other_client = make_user(role="client", phone="0555000003")
    worker = make_worker(phone="0555000002")
    job_request = make_request_for(client, worker)
    login(api_client, other_client)

    response = api_client.post(
        reverse("request-review", args=[job_request.id]),
        {"rating": 5},
        format="json",
    )

    assert response.status_code == 403
    assert not Review.objects.exists()


def test_create_review_requires_a_completed_request(api_client):
    client = make_user(role="client", phone="0555000001")
    worker = make_worker(phone="0555000002")
    job_request = make_request_for(client, worker, status="worker_confirmed")
    login(api_client, client)

    response = api_client.post(
        reverse("request-review", args=[job_request.id]),
        {"rating": 5},
        format="json",
    )

    assert response.status_code == 409
    assert not Review.objects.exists()


def test_create_review_is_once_per_request(api_client):
    client = make_user(role="client", phone="0555000001")
    worker = make_worker(phone="0555000002")
    job_request = make_request_for(client, worker)
    login(api_client, client)
    url = reverse("request-review", args=[job_request.id])
    assert api_client.post(url, {"rating": 5}, format="json").status_code == 201

    response = api_client.post(url, {"rating": 1}, format="json")

    assert response.status_code == 409
    assert Review.objects.filter(request_id=job_request.id).count() == 1


def test_create_review_validates_the_rating_and_unknown_request(api_client):
    client = make_user(role="client", phone="0555000001")
    worker = make_worker(phone="0555000002")
    job_request = make_request_for(client, worker)
    login(api_client, client)
    url = reverse("request-review", args=[job_request.id])

    assert api_client.post(url, {"rating": 0}, format="json").status_code == 400
    assert api_client.post(url, {"rating": 6}, format="json").status_code == 400
    assert (
        api_client.post(
            reverse("request-review", args=[999999]), {"rating": 5}, format="json"
        ).status_code
        == 404
    )


def test_create_review_is_client_only_and_requires_login(api_client):
    client = make_user(role="client", phone="0555000001")
    worker = make_worker(phone="0555000002")
    job_request = make_request_for(client, worker)
    url = reverse("request-review", args=[job_request.id])

    assert api_client.post(url, {"rating": 5}, format="json").status_code == 401
    login(api_client, worker)
    assert api_client.post(url, {"rating": 5}, format="json").status_code == 403


def test_worker_reviews_are_public_and_paginated(api_client):
    client = make_user(role="client", phone="0555000001")
    worker = make_worker(phone="0555000002")
    other_worker = make_worker(phone="0555000003")
    older = make_request_for(client, worker)
    newer = make_request_for(client, worker)
    other_request = make_request_for(client, other_worker)

    old_review = review_services.create_review(
        request_id=older.id, client_user_id=client.id, rating=4
    )
    new_review = review_services.create_review(
        request_id=newer.id, client_user_id=client.id, rating=5, comment="Excellent."
    )
    review_services.create_review(request_id=other_request.id, client_user_id=client.id, rating=3)

    profile = worker_selectors.get_profile(user_id=worker.id)
    login(api_client, make_user(role="worker", phone="0555000004"))
    url = reverse("worker-reviews", args=[profile.id])
    response = api_client.get(url)

    assert response.status_code == 200
    assert response.data["count"] == 2
    assert [review["id"] for review in response.data["results"]] == [
        new_review.id,
        old_review.id,
    ]
    assert response.data["results"][0]["comment"] == "Excellent."

    page = api_client.get(url, {"limit": 1})
    assert page.status_code == 200
    assert len(page.data["results"]) == 1
    assert page.data["next"] is not None
    assert api_client.get(reverse("worker-reviews", args=[999999])).status_code == 404


def test_worker_reviews_require_login(api_client):
    assert api_client.get(reverse("worker-reviews", args=[1])).status_code == 401
