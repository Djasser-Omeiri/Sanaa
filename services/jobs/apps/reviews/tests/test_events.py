"""M1.3: a new review is announced once with review.created (with the rating), only when
it is saved."""

import pytest
from sanaa_common.exceptions import ApplicationError, Conflict

from apps.reviews import services

from .test_services import make_request_for, make_user, make_worker

pytestmark = pytest.mark.django_db


def test_review_publishes_review_created_with_the_rating(
    published, django_capture_on_commit_callbacks
):
    client = make_user(role="client", phone="0555000001")
    worker = make_worker(phone="0555000002")
    job_request = make_request_for(client, worker)

    with django_capture_on_commit_callbacks(execute=True):
        review = services.create_review(
            request_id=job_request.id, client_user_id=client.id, rating=5
        )

    assert published == [
        (
            "review.created",
            {
                "review_id": review.id,
                "request_id": job_request.id,
                "worker_user_id": worker.id,
                "rating": 5,
            },
        )
    ]


@pytest.mark.parametrize("rating", [0, 6])
def test_a_review_with_a_bad_rating_publishes_nothing(
    rating, published, django_capture_on_commit_callbacks
):
    client = make_user(role="client", phone="0555000001")
    worker = make_worker(phone="0555000002")
    job_request = make_request_for(client, worker)

    with django_capture_on_commit_callbacks(execute=True):
        with pytest.raises(ApplicationError):
            services.create_review(
                request_id=job_request.id, client_user_id=client.id, rating=rating
            )
    assert published == []


def test_a_second_review_publishes_nothing(published, django_capture_on_commit_callbacks):
    client = make_user(role="client", phone="0555000001")
    worker = make_worker(phone="0555000002")
    job_request = make_request_for(client, worker)
    services.create_review(request_id=job_request.id, client_user_id=client.id, rating=4)

    with django_capture_on_commit_callbacks(execute=True):
        with pytest.raises(Conflict):
            services.create_review(request_id=job_request.id, client_user_id=client.id, rating=2)
    assert published == []


def test_a_review_before_the_job_is_done_publishes_nothing(
    published, django_capture_on_commit_callbacks
):
    client = make_user(role="client", phone="0555000001")
    worker = make_worker(phone="0555000002")
    job_request = make_request_for(client, worker, status="worker_confirmed")

    with django_capture_on_commit_callbacks(execute=True):
        with pytest.raises(Conflict):
            services.create_review(request_id=job_request.id, client_user_id=client.id, rating=4)
    assert published == []
