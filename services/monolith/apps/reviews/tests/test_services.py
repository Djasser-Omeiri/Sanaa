from decimal import Decimal

import pytest
from sanaa_common.exceptions import ApplicationError, Conflict, Forbidden, NotFound

from apps.accounts import services as account_services
from apps.jobs import selectors as job_selectors
from apps.jobs import services as job_services
from apps.jobs.tests.factories import approve
from apps.reviews import services
from apps.reviews.models import Review
from apps.workers import selectors as worker_selectors
from apps.workers import services as worker_services

PASSWORD = "Str0ng-Pass-2026"

pytestmark = pytest.mark.django_db


def make_user(*, role: str, phone: str):
    return account_services.register_user(
        full_name=f"{role.title()} User", password=PASSWORD, role=role, phone=phone
    ).user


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


def test_create_review_uses_the_request_ids_and_updates_the_score():
    client = make_user(role="client", phone="0555000001")
    worker = make_worker(phone="0555000002")
    job_request = make_request_for(client, worker)

    review = services.create_review(
        request_id=job_request.id,
        client_user_id=client.id,
        rating=4,
        comment="  Great work.  ",
    )

    assert review.request_id == job_request.id
    assert review.client_user_id == client.id
    assert review.worker_user_id == worker.id
    assert review.rating == 4
    assert review.comment == "Great work."
    profile = worker_selectors.get_profile(user_id=worker.id)
    assert profile.score == 4
    assert profile.review_count == 1


def test_create_review_accepts_an_empty_comment():
    client = make_user(role="client", phone="0555000001")
    worker = make_worker(phone="0555000002")
    job_request = make_request_for(client, worker)

    review = services.create_review(
        request_id=job_request.id,
        client_user_id=client.id,
        rating=5,
    )

    assert review.comment == ""
    assert worker_selectors.get_profile(user_id=worker.id).score == 5


def test_each_review_updates_the_weighted_average():
    client = make_user(role="client", phone="0555000001")
    worker = make_worker(phone="0555000002")
    first = make_request_for(client, worker)
    second = make_request_for(client, worker)

    services.create_review(request_id=first.id, client_user_id=client.id, rating=5)
    services.create_review(request_id=second.id, client_user_id=client.id, rating=2)

    profile = worker_selectors.get_profile(user_id=worker.id)
    assert profile.score == pytest.approx(3.5)
    assert profile.review_count == 2


def test_only_the_request_owner_can_review():
    client = make_user(role="client", phone="0555000001")
    other_client = make_user(role="client", phone="0555000003")
    worker = make_worker(phone="0555000002")
    job_request = make_request_for(client, worker)

    with pytest.raises(Forbidden):
        services.create_review(
            request_id=job_request.id,
            client_user_id=other_client.id,
            rating=5,
        )

    assert not Review.objects.exists()


def test_only_completed_requests_can_be_reviewed():
    client = make_user(role="client", phone="0555000001")
    worker = make_worker(phone="0555000002")
    open_request = make_request_for(client, worker, status="open")
    confirmed_request = make_request_for(client, worker, status="worker_confirmed")

    with pytest.raises(Conflict):
        services.create_review(
            request_id=open_request.id,
            client_user_id=client.id,
            rating=5,
        )
    with pytest.raises(Conflict):
        services.create_review(
            request_id=confirmed_request.id,
            client_user_id=client.id,
            rating=5,
        )

    assert not Review.objects.exists()


def test_a_request_can_only_be_reviewed_once():
    client = make_user(role="client", phone="0555000001")
    worker = make_worker(phone="0555000002")
    job_request = make_request_for(client, worker)
    services.create_review(request_id=job_request.id, client_user_id=client.id, rating=5)

    with pytest.raises(Conflict):
        services.create_review(
            request_id=job_request.id,
            client_user_id=client.id,
            rating=1,
        )

    assert Review.objects.filter(request_id=job_request.id).count() == 1
    profile = worker_selectors.get_profile(user_id=worker.id)
    assert profile.score == 5
    assert profile.review_count == 1


def test_rating_must_be_between_one_and_five():
    client = make_user(role="client", phone="0555000001")
    worker = make_worker(phone="0555000002")
    job_request = make_request_for(client, worker)

    for rating in (0, 6):
        with pytest.raises(ApplicationError):
            services.create_review(
                request_id=job_request.id,
                client_user_id=client.id,
                rating=rating,
            )

    assert not Review.objects.exists()
    assert worker_selectors.get_profile(user_id=worker.id).score == 0


def test_reviewing_an_unknown_request_is_not_found():
    client = make_user(role="client", phone="0555000001")

    with pytest.raises(NotFound):
        services.create_review(request_id=999999, client_user_id=client.id, rating=5)


def test_list_reviews_for_a_worker_is_newest_first_and_filtered():
    client = make_user(role="client", phone="0555000001")
    worker = make_worker(phone="0555000002")
    other_worker = make_worker(phone="0555000003")
    older = make_request_for(client, worker)
    newer = make_request_for(client, worker)
    other_request = make_request_for(client, other_worker)

    old_review = services.create_review(request_id=older.id, client_user_id=client.id, rating=4)
    new_review = services.create_review(request_id=newer.id, client_user_id=client.id, rating=5)
    services.create_review(request_id=other_request.id, client_user_id=client.id, rating=3)

    profile = worker_selectors.get_profile(user_id=worker.id)
    reviews = list(services.list_reviews_for_worker(worker_id=profile.id))

    assert reviews == [new_review, old_review]
    with pytest.raises(NotFound):
        services.list_reviews_for_worker(worker_id=999999)
