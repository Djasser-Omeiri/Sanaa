from decimal import Decimal

import pytest
from sanaa_common.exceptions import Conflict, Forbidden, NotFound

from apps.jobs import services
from apps.jobs.models import Application, JobRequest

pytestmark = pytest.mark.django_db


def apply(job_request, worker):
    return services.apply_to_request(request_id=job_request.id, worker_user_id=worker.user.id)


def test_worker_applies_to_open_request(open_request, approved_worker):
    application = apply(open_request, approved_worker)
    assert application.status == Application.Status.APPLIED
    assert application.request_id == open_request.id
    assert application.worker_user_id == approved_worker.user.id


def test_cannot_apply_twice(open_request, approved_worker):
    apply(open_request, approved_worker)
    with pytest.raises(Conflict):
        apply(open_request, approved_worker)
    assert Application.objects.count() == 1


def test_unknown_request(approved_worker):
    with pytest.raises(NotFound):
        services.apply_to_request(request_id=999_999, worker_user_id=approved_worker.user.id)


@pytest.mark.parametrize(
    "closed_status", [JobRequest.Status.WORKER_CONFIRMED, JobRequest.Status.COMPLETED]
)
def test_cannot_apply_to_a_request_that_is_not_open(open_request, approved_worker, closed_status):
    open_request.status = closed_status
    open_request.save()
    with pytest.raises(Conflict):
        apply(open_request, approved_worker)


def test_worker_without_the_trade_cannot_apply(open_request, wrong_trade_worker):
    with pytest.raises(Forbidden):
        apply(open_request, wrong_trade_worker)
    assert not Application.objects.exists()


def test_worker_without_a_profile_cannot_apply(open_request, worker_auth):
    with pytest.raises(Forbidden):
        apply(open_request, worker_auth)


def test_two_workers_can_apply_to_the_same_request(
    open_request, approved_worker, other_worker_auth, trade_id
):
    from apps.workers import services as worker_services

    worker_services.create_profile(
        roles=["worker"],
        user_id=other_worker_auth.user.id,
        base_latitude=Decimal("36.7"),
        base_longitude=Decimal("3.2"),
        search_radius_km=10,
        trade_ids=[trade_id],
    )
    apply(open_request, approved_worker)
    apply(open_request, other_worker_auth)
    assert open_request.applications.count() == 2


def test_database_refuses_two_confirmed_applications(open_request, approved_worker):
    """The model constraint used later by task C3.1 (FP9)."""
    from django.db import IntegrityError, transaction

    Application.objects.create(
        request=open_request, worker_user_id=approved_worker.user.id, status="confirmed"
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        Application.objects.create(request=open_request, worker_user_id=123, status="confirmed")
