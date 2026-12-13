"""M4.1: the outbox and its relay.

- an action writes exactly one outbox row, in its own transaction; a rollback writes none;
- the relay (apps/jobs/outbox.py) marks a row sent only after RabbitMQ confirmed it, keeps it
  unsent when anything fails, and sends it on the next loop;
- the message is the envelope of section 5, persistent, on the exchange sanaa.events;
- the API never talks to RabbitMQ, so it works while RabbitMQ is down.

The tests use a fake channel: no RabbitMQ is needed.
"""

import json
import os
import signal
import uuid
from datetime import datetime, timedelta
from types import SimpleNamespace

import pika
import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import OperationalError, transaction
from django.urls import reverse
from django.utils import timezone
from jsonschema import ValidationError
from sanaa_common import contracts

from apps.jobs import events, outbox, services
from apps.jobs.models import OutboxEvent

pytestmark = pytest.mark.django_db

COMPLETED = {"request_id": 1, "client_user_id": 2, "worker_user_id": 3}


# ---------------------------------------------------------------- fakes
class FakeChannel:
    """Records the published messages, like a RabbitMQ that confirms everything.

    fail: an exception raised by basic_publish (RabbitMQ refused it, or the connection broke).
    on_publish: called after each message (for example to send SIGTERM).
    """

    def __init__(self, fail=None, on_publish=None):
        self.fail = fail
        self.on_publish = on_publish
        self.messages = []
        self.closed = False
        self.connection = SimpleNamespace(close=self._close)

    def _close(self):
        self.closed = True

    def basic_publish(self, *, exchange, routing_key, body, properties, mandatory):
        if self.fail is not None:
            raise self.fail
        message = json.loads(body)
        # The row is still unsent while RabbitMQ has not confirmed the message.
        assert OutboxEvent.objects.get(event_id=message["event_id"]).sent_at is None
        self.messages.append(
            {
                "exchange": exchange,
                "routing_key": routing_key,
                "body": message,
                "properties": properties,
                "mandatory": mandatory,
            }
        )
        if self.on_publish:
            self.on_publish(self)


class Clock:
    """A sleep() that never waits; it can stop the relay once it slept long enough."""

    def __init__(self, relay=None, stop_after=None):
        self.relay = relay
        self.stop_after = stop_after
        self.slept = 0.0

    def __call__(self, seconds):
        self.slept += seconds
        if self.relay and self.stop_after is not None and self.slept >= self.stop_after:
            self.relay.stop()


def connections(*channels_or_errors):
    """A connect() that gives these channels (or raises these errors) one after the other."""
    queue = list(channels_or_errors)

    def connect(url):
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return connect


def save(name="request.completed", data=COMPLETED, **fields) -> OutboxEvent:
    """An outbox row, as events.publish would write it."""
    return OutboxEvent.objects.create(name=name, data=dict(data), **fields)


def unsent() -> list[int]:
    return list(OutboxEvent.objects.filter(sent_at__isnull=True).values_list("id", flat=True))


@pytest.fixture
def keep_signal_handlers():
    """The relay installs SIGTERM and SIGINT handlers: put pytest's back afterwards."""
    saved = {sig: signal.getsignal(sig) for sig in (signal.SIGTERM, signal.SIGINT)}
    yield
    for sig, handler in saved.items():
        signal.signal(sig, handler)


# ---------------------------------------------------------------- writing the rows
def test_an_action_writes_exactly_one_row_in_its_transaction(open_request, approved_worker):
    services.apply_to_request(request_id=open_request.id, worker_user_id=approved_worker.user.id)

    row = OutboxEvent.objects.get()
    assert row.name == "application.created"
    assert row.data["worker_user_id"] == approved_worker.user.id
    assert row.sent_at is None  # waits for the relay


def test_a_rollback_writes_no_row(open_request, approved_worker):
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            services.apply_to_request(
                request_id=open_request.id, worker_user_id=approved_worker.user.id
            )
            assert OutboxEvent.objects.count() == 1  # written with the application...
            raise RuntimeError("something later failed")
    assert not OutboxEvent.objects.exists()  # ...and undone with it


def test_a_payload_that_breaks_the_schema_is_refused():
    with pytest.raises(ValidationError):
        with transaction.atomic():
            events.publish("request.completed", {**COMPLETED, "phone": "0555000000"})
    with pytest.raises(ValidationError):
        with transaction.atomic():
            events.publish("request.completed", {"request_id": 1})  # missing fields
    assert not OutboxEvent.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_publish_refuses_to_run_outside_a_transaction():
    """Outside transaction.atomic the row could be saved while the change is not."""
    with pytest.raises(RuntimeError, match="transaction.atomic"):
        events.publish("request.completed", COMPLETED)
    assert not OutboxEvent.objects.exists()


# ---------------------------------------------------------------- the envelope
def test_the_envelope_has_the_five_keys_of_section_5():
    row = save()
    envelope = events.envelope(row)

    assert set(envelope) == {"event_id", "name", "version", "occurred_at", "data"}
    assert uuid.UUID(envelope["event_id"]) == row.event_id
    assert envelope["name"] == "request.completed"
    assert envelope["version"] == 1
    assert datetime.fromisoformat(envelope["occurred_at"]) == row.occurred_at
    assert envelope["data"] == COMPLETED
    contracts.validate_event(envelope["name"], envelope["data"])
    assert json.loads(json.dumps(envelope)) == envelope  # plain JSON


def test_every_row_gets_its_own_event_id():
    assert save().event_id != save().event_id


# ---------------------------------------------------------------- the relay
def test_a_row_is_marked_sent_only_after_the_publish_succeeded():
    row = save()
    channel = FakeChannel()  # checks the row is still unsent during basic_publish

    assert outbox.send_batch(channel) == 1

    row.refresh_from_db()
    assert row.sent_at is not None
    [message] = channel.messages
    assert message["exchange"] == "sanaa.events"
    assert message["routing_key"] == "request.completed"
    assert message["body"] == events.envelope(row)
    assert message["properties"].delivery_mode == pika.DeliveryMode.Persistent.value
    assert message["properties"].content_type == "application/json"
    assert message["properties"].message_id == str(row.event_id)
    assert message["mandatory"] is True


@pytest.mark.parametrize(
    "error",
    [
        pika.exceptions.NackError([]),  # RabbitMQ did not store it
        pika.exceptions.UnroutableError([]),  # no queue for this routing key
        pika.exceptions.StreamLostError("connection lost"),
    ],
)
def test_a_failing_channel_leaves_the_row_unsent(error):
    save()
    with pytest.raises(type(error)):
        outbox.send_batch(FakeChannel(fail=error))
    assert len(unsent()) == 1


def test_after_a_failure_the_relay_reconnects_and_the_next_loop_sends_it():
    row = save()
    broken, working = FakeChannel(fail=pika.exceptions.StreamLostError("lost")), FakeChannel()
    relay = outbox.Relay("amqp://test", connect=connections(broken, working))
    clock = Clock(relay, stop_after=3)  # 2 s after the error, then 1 s idle: stop
    relay.sleep = clock

    relay.run()

    assert broken.closed  # the broken connection was dropped
    assert [m["body"]["event_id"] for m in working.messages] == [str(row.event_id)]
    assert unsent() == []
    assert clock.slept >= outbox.RETRY_SECONDS


def test_rabbitmq_down_at_start_the_relay_waits_two_seconds_and_tries_again():
    save()
    down = pika.exceptions.AMQPConnectionError("Connection refused")
    working = FakeChannel()
    relay = outbox.Relay("amqp://test", connect=connections(down, down, working))
    clock = Clock(relay, stop_after=2 * outbox.RETRY_SECONDS + outbox.IDLE_SECONDS)
    relay.sleep = clock

    relay.run()

    assert len(working.messages) == 1 and unsent() == []
    assert clock.slept == pytest.approx(2 * outbox.RETRY_SECONDS + outbox.IDLE_SECONDS)


def test_a_database_error_is_retried_too(monkeypatch):
    save()
    monkeypatch.setattr(outbox.db_connection, "close", lambda: None)  # keep the test's transaction
    relay = outbox.Relay(
        "amqp://test",
        connect=connections(FakeChannel(fail=OperationalError("jobs-db restarted")), FakeChannel()),
    )
    relay.sleep = Clock(relay, stop_after=3)
    relay.run()
    assert unsent() == []


def test_the_rows_go_out_in_id_order_fifty_at_a_time():
    rows = [save(data={**COMPLETED, "request_id": n}) for n in range(1, 61)]
    channel = FakeChannel()

    assert outbox.send_batch(channel) == 50
    assert outbox.send_batch(channel) == 10
    assert outbox.send_batch(channel) == 0
    assert [m["body"]["event_id"] for m in channel.messages] == [str(r.event_id) for r in rows]


def test_sent_rows_are_not_sent_again():
    save(sent_at=timezone.now())
    waiting = save()
    channel = FakeChannel()
    outbox.send_batch(channel)
    assert [m["body"]["event_id"] for m in channel.messages] == [str(waiting.event_id)]


def test_once_sends_everything_waiting_then_returns():
    for _ in range(3):
        save()
    channel = FakeChannel()
    outbox.Relay("amqp://test", connect=connections(channel), batch_size=2).run(once=True)
    assert len(channel.messages) == 3 and unsent() == []
    assert channel.closed


def test_sigterm_stops_the_relay_cleanly_after_the_current_event(keep_signal_handlers):
    first, second = save(), save()

    def terminate(channel):  # docker compose stop, while the first event is being sent
        os.kill(os.getpid(), signal.SIGTERM)

    channel = FakeChannel(on_publish=terminate)
    relay = outbox.Relay("amqp://test", connect=connections(channel), sleep=Clock())
    relay.install_signal_handlers()

    relay.run()  # returns instead of looping forever

    assert relay.stopping and channel.closed
    first.refresh_from_db()
    assert first.sent_at is not None  # the event in progress was finished and marked
    assert unsent() == [second.id]  # the next one waits for the next start


# ---------------------------------------------------------------- the commands
def test_publish_outbox_needs_rabbitmq_url(settings):
    settings.RABBITMQ_URL = ""
    with pytest.raises(CommandError, match="RABBITMQ_URL"):
        call_command("publish_outbox", "--once")


def test_publish_outbox_once_sends_the_waiting_events(settings, monkeypatch, keep_signal_handlers):
    settings.RABBITMQ_URL = "amqp://sanaa:secret@rabbitmq:5672/sanaa"
    channel = FakeChannel()
    urls = []
    monkeypatch.setattr(outbox, "connect", lambda url: urls.append(url) or channel)
    save()

    call_command("publish_outbox", "--once")

    assert urls == ["amqp://sanaa:secret@rabbitmq:5672/sanaa"]
    assert len(channel.messages) == 1 and unsent() == []


def test_publish_outbox_once_fails_when_rabbitmq_is_down(
    settings, monkeypatch, keep_signal_handlers
):
    settings.RABBITMQ_URL = "amqp://sanaa:secret@rabbitmq:5672/sanaa"

    def down(url):
        raise pika.exceptions.AMQPConnectionError("Connection refused")

    monkeypatch.setattr(outbox, "connect", down)
    save()
    with pytest.raises(CommandError, match="AMQPConnectionError"):
        call_command("publish_outbox", "--once")
    assert len(unsent()) == 1


def test_purge_outbox_deletes_only_rows_sent_more_than_seven_days_ago():
    now = timezone.now()
    old = save(sent_at=now - timedelta(days=8))
    recent = save(sent_at=now - timedelta(days=6))
    waiting = save(occurred_at=now - timedelta(days=30))  # never sent: never deleted

    call_command("purge_outbox")

    assert set(OutboxEvent.objects.values_list("id", flat=True)) == {recent.id, waiting.id}
    assert not OutboxEvent.objects.filter(id=old.id).exists()


def test_purge_outbox_days_option():
    save(sent_at=timezone.now() - timedelta(days=2))
    call_command("purge_outbox", "--days", "1")
    assert not OutboxEvent.objects.exists()


# ---------------------------------------------------------------- the API and RabbitMQ
def test_the_api_works_while_rabbitmq_is_down(
    api_client, approved_worker, client_auth, open_request, monkeypatch
):
    """Apply and confirm return success without RabbitMQ; their events wait in the outbox."""

    def no_rabbitmq(*args, **kwargs):
        raise AssertionError("the API must never connect to RabbitMQ")

    monkeypatch.setattr(pika, "BlockingConnection", no_rabbitmq)

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {approved_worker.access}")
    applied = api_client.post(reverse("request-apply", kwargs={"request_id": open_request.id}))
    assert applied.status_code == 201, applied.data

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {client_auth.access}")
    confirmed = api_client.post(
        reverse(
            "request-confirm",
            kwargs={"request_id": open_request.id, "application_id": applied.data["id"]},
        )
    )
    assert confirmed.status_code == 200, confirmed.data

    assert [(e.name, e.sent_at) for e in OutboxEvent.objects.all()] == [
        ("application.created", None),
        ("application.confirmed", None),
    ]
