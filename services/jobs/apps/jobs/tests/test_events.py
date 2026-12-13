"""M1.3: each action of jobs announces what happened through events.publish,
once, with the data of section 5, and only when the change is saved. review.created is
tested with the reviews module (apps/reviews/tests/test_events.py)."""

import logging
from decimal import Decimal

import pytest
from django.db import transaction
from sanaa_common.exceptions import Conflict, Forbidden

from apps.jobs import events, services
from apps.jobs.models import Application
from tests import fake_workers

pytestmark = pytest.mark.django_db


def give_profile(auth, trade_id):
    fake_workers.create_profile(
        roles=["worker"],
        user_id=auth.user.id,
        base_latitude=Decimal("36.7"),
        base_longitude=Decimal("3.2"),
        search_radius_km=10,
        trade_ids=[trade_id],
    )
    return auth


def apply(job_request, auth):
    return services.apply_to_request(request_id=job_request.id, worker_user_id=auth.user.id)


def confirm(job_request, application, client_auth):
    return services.confirm_worker(
        request_id=job_request.id, application_id=application.id, client_user_id=client_auth.user.id
    )


def complete(job_request, client_auth):
    return services.complete_request(request_id=job_request.id, client_user_id=client_auth.user.id)


# ---- application.created ----
def test_apply_publishes_application_created_once(
    open_request, client_auth, approved_worker, published, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        apply(open_request, approved_worker)

    assert published == [
        (
            "application.created",
            {
                "request_id": open_request.id,
                "client_user_id": client_auth.user.id,
                "worker_user_id": approved_worker.user.id,
            },
        )
    ]


def test_a_refused_apply_publishes_nothing(
    open_request, approved_worker, wrong_trade_worker, published, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        with pytest.raises(Forbidden):
            apply(open_request, wrong_trade_worker)  # not the request's trade
    apply_once = apply(open_request, approved_worker)
    with django_capture_on_commit_callbacks(execute=True):
        with pytest.raises(Conflict):
            apply(open_request, approved_worker)  # already applied
    assert apply_once is not None
    assert [name for name, _ in published] == []  # the first apply ran outside the capture


def test_a_rolled_back_apply_publishes_nothing(
    open_request, approved_worker, published, django_capture_on_commit_callbacks
):
    """If something after the apply fails, the whole transaction is undone, and so is the event."""
    with django_capture_on_commit_callbacks(execute=True):
        with pytest.raises(RuntimeError):
            with transaction.atomic():
                apply(open_request, approved_worker)
                raise RuntimeError("something later failed")

    assert published == []
    assert not Application.objects.filter(request=open_request).exists()


# ---- application.confirmed and application.not_selected ----
def test_confirm_publishes_confirmed_and_one_not_selected_per_other_applicant(
    open_request,
    client_auth,
    approved_worker,
    other_worker_auth,
    trade_id,
    published,
    django_capture_on_commit_callbacks,
):
    give_profile(other_worker_auth, trade_id)
    chosen = apply(open_request, approved_worker)
    apply(open_request, other_worker_auth)

    with django_capture_on_commit_callbacks(execute=True):
        confirm(open_request, chosen, client_auth)

    assert published == [
        (
            "application.confirmed",
            {
                "request_id": open_request.id,
                "client_user_id": client_auth.user.id,
                "worker_user_id": approved_worker.user.id,
            },
        ),
        (
            "application.not_selected",
            {"request_id": open_request.id, "worker_user_id": other_worker_auth.user.id},
        ),
    ]


def test_confirm_with_a_single_applicant_publishes_no_not_selected(
    open_request, client_auth, approved_worker, published, django_capture_on_commit_callbacks
):
    chosen = apply(open_request, approved_worker)
    with django_capture_on_commit_callbacks(execute=True):
        confirm(open_request, chosen, client_auth)
    assert [name for name, _ in published] == ["application.confirmed"]


def test_a_refused_confirm_publishes_nothing(
    open_request,
    client_auth,
    other_client_auth,
    approved_worker,
    published,
    django_capture_on_commit_callbacks,
):
    chosen = apply(open_request, approved_worker)
    with django_capture_on_commit_callbacks(execute=True):
        with pytest.raises(Forbidden):
            confirm(open_request, chosen, other_client_auth)  # not the owner
    assert published == []


# ---- request.completed ----
def test_complete_publishes_request_completed_with_the_confirmed_worker(
    open_request, client_auth, approved_worker, published, django_capture_on_commit_callbacks
):
    confirm(open_request, apply(open_request, approved_worker), client_auth)

    with django_capture_on_commit_callbacks(execute=True):
        complete(open_request, client_auth)

    assert published == [
        (
            "request.completed",
            {
                "request_id": open_request.id,
                "client_user_id": client_auth.user.id,
                "worker_user_id": approved_worker.user.id,
            },
        )
    ]


def test_completing_twice_publishes_once(
    open_request, client_auth, approved_worker, published, django_capture_on_commit_callbacks
):
    confirm(open_request, apply(open_request, approved_worker), client_auth)
    with django_capture_on_commit_callbacks(execute=True):
        complete(open_request, client_auth)
        with pytest.raises(Conflict):
            complete(open_request, client_auth)
    assert [name for name, _ in published] == ["request.completed"]


def test_completing_without_a_confirmed_worker_publishes_nothing(
    open_request, client_auth, published, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        with pytest.raises(Conflict):
            complete(open_request, client_auth)
    assert published == []


# ---- the data never carries personal details ----
def test_no_event_carries_names_or_phone_numbers(
    open_request, client_auth, approved_worker, published, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        chosen = apply(open_request, approved_worker)
        confirm(open_request, chosen, client_auth)
        complete(open_request, client_auth)

    assert [name for name, _ in published] == [
        "application.created",
        "application.confirmed",
        "request.completed",
    ]
    allowed = {"request_id", "client_user_id", "worker_user_id"}
    for _, data in published:
        assert set(data) <= allowed
        assert all(isinstance(value, int) for value in data.values())


# ---- publish itself (first version: a log line) ----
def test_publish_writes_one_log_line(caplog):
    with caplog.at_level(logging.INFO, logger="apps.jobs.events"):
        events.publish("request.completed", {"request_id": 1, "worker_user_id": 2})
    assert caplog.messages == ['event request.completed {"request_id": 1, "worker_user_id": 2}']


def test_publish_refuses_an_unknown_event():
    with pytest.raises(ValueError):
        events.publish("request.exploded", {})


# ---- M3.5: the events follow their contracts (libs/sanaa_common/.../contracts/events) ----
def test_every_event_name_has_a_contract():
    from sanaa_common import contracts

    assert set(events.EVENT_NAMES) == set(contracts.EVENTS)


def test_the_whole_story_publishes_events_that_follow_their_contracts(
    open_request,
    client_auth,
    approved_worker,
    other_worker_auth,
    trade_id,
    published,
    django_capture_on_commit_callbacks,
):
    """The published fixture validates each event: the four of jobs go through it here, and
    review.created in apps/reviews/tests/test_events.py."""
    give_profile(other_worker_auth, trade_id)
    with django_capture_on_commit_callbacks(execute=True):
        chosen = apply(open_request, approved_worker)
        apply(open_request, other_worker_auth)
        confirm(open_request, chosen, client_auth)
        complete(open_request, client_auth)
    assert {name for name, _ in published} == {
        "application.created",
        "application.confirmed",
        "application.not_selected",
        "request.completed",
    }


def test_an_event_that_breaks_its_contract_fails_the_publisher_test(published):
    """A renamed field would be caught: the published fixture validates the data."""
    from jsonschema import ValidationError

    with pytest.raises(ValidationError):
        events.publish("request.completed", {"request": 1, "worker_user_id": 2})
