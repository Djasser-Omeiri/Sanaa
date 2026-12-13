"""M4.2: which users receive a notification, and the transaction of handle_event."""

import uuid

import pytest
from sanaa_common import contracts

from apps.notifications import services
from apps.notifications.models import Notification, ProcessedEvent
from apps.notifications.services import AlreadyProcessed, handle_event

pytestmark = pytest.mark.django_db


def event(name: str, *, event_id=None) -> dict:
    return {
        "event_id": str(event_id or uuid.uuid4()),
        "name": name,
        "version": 1,
        "occurred_at": "2026-12-13T21:40:00.123456+00:00",
        "data": contracts.examples(name)[0],
    }


@pytest.mark.parametrize(
    ("name", "recipient_fields"),
    [
        ("application.created", ("client_user_id",)),
        ("application.confirmed", ("worker_user_id",)),
        ("application.not_selected", ("worker_user_id",)),
        ("request.completed", ("client_user_id", "worker_user_id")),
        ("review.created", ("worker_user_id",)),
    ],
)
def test_each_event_notifies_only_the_right_users(name, recipient_fields):
    message = event(name)
    data = message["data"]

    handle_event(message)

    notifications = list(Notification.objects.order_by("id"))
    assert [(n.user_id, n.kind, n.data, n.read_at) for n in notifications] == [
        (data[field], name, data, None) for field in recipient_fields
    ]


def test_an_existing_event_id_creates_nothing_new():
    message = event("request.completed")

    handle_event(message)
    with pytest.raises(AlreadyProcessed):
        handle_event(message)

    assert Notification.objects.count() == 2
    assert ProcessedEvent.objects.count() == 1
    assert str(ProcessedEvent.objects.get().event_id) == message["event_id"]


def test_a_failure_rolls_back_the_event_id_and_its_notifications(monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("notifications-db refused the insert")

    monkeypatch.setattr(services, "create_notifications", fail)

    with pytest.raises(RuntimeError):
        handle_event(event("application.created"))

    assert not ProcessedEvent.objects.exists()
    assert not Notification.objects.exists()


def test_request_completed_creates_one_notification_per_distinct_user():
    message = event("request.completed")
    message["data"]["worker_user_id"] = message["data"]["client_user_id"]

    handle_event(message)

    assert [n.user_id for n in Notification.objects.all()] == [message["data"]["client_user_id"]]


def test_an_unknown_name_is_not_a_recipient_rule():
    with pytest.raises(services.UnknownEvent):
        services.recipients("something.new", {})
