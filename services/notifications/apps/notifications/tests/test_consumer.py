"""M4.2: the consumer acknowledges after saving, ignores repeats, and rejects bad messages.

The tests use fake channels: no RabbitMQ is needed.
"""

import json
import uuid
from types import SimpleNamespace

import pika
import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError
from sanaa_common import contracts

from apps.notifications import consumer
from apps.notifications.models import Notification, ProcessedEvent

pytestmark = pytest.mark.django_db


class FakeChannel:
    """Records acknowledgements and rejects; connection.close is harmless."""

    def __init__(self, on_ack=None):
        self.acked = []
        self.nacked = []
        self.rejected = []
        self.closed = False
        self.on_ack = on_ack
        self.connection = SimpleNamespace(
            close=self._close,
            add_callback_threadsafe=lambda callback: callback(),
        )

    def _close(self):
        self.closed = True

    def basic_ack(self, delivery_tag):
        if self.on_ack:
            self.on_ack()
        self.acked.append(delivery_tag)

    def basic_nack(self, delivery_tag, requeue):
        self.nacked.append((delivery_tag, requeue))

    def basic_reject(self, delivery_tag, requeue):
        self.rejected.append((delivery_tag, requeue))


class TopologyChannel:
    """Records the exchanges, queues and bindings that declare_topology makes."""

    def __init__(self):
        self.exchanges = []
        self.queues = []
        self.bindings = []

    def exchange_declare(self, *, exchange, exchange_type, durable):
        self.exchanges.append((exchange, exchange_type, durable))

    def queue_declare(self, *, queue, durable, arguments):
        self.queues.append((queue, durable, arguments))

    def queue_bind(self, *, queue, exchange, routing_key=""):
        self.bindings.append((queue, exchange, routing_key))


class ConnectingChannel(TopologyChannel):
    """Records the prefetch and the consumer registration that connect makes."""

    def __init__(self):
        super().__init__()
        self.qos = []
        self.consumers = []

    def basic_qos(self, *, prefetch_count):
        self.qos.append(prefetch_count)

    def basic_consume(self, *, queue, on_message_callback, auto_ack):
        self.consumers.append((queue, on_message_callback, auto_ack))


class ConsumingChannel(FakeChannel):
    """start_consuming fails once or stops the Consumer, like a real pika channel."""

    def __init__(self, owner, error=None):
        super().__init__()
        self.owner = owner
        self.error = error
        self.stop_called = False

    def start_consuming(self):
        if self.error is not None:
            raise self.error
        self.owner.stop()

    def stop_consuming(self):
        self.stop_called = True


def message(name: str, data=None, *, event_id=None, **fields) -> bytes:
    envelope = {
        "event_id": str(event_id or uuid.uuid4()),
        "name": name,
        "version": 1,
        "occurred_at": "2026-12-13T21:40:00.123456+00:00",
        "data": contracts.examples(name)[0] if data is None else data,
        **fields,
    }
    return json.dumps(envelope).encode()


def method(delivery_tag: int):
    return SimpleNamespace(delivery_tag=delivery_tag)


def test_a_message_is_acknowledged_after_its_notifications_are_saved():
    seen = []

    def check_saved():
        seen.append((Notification.objects.count(), ProcessedEvent.objects.count()))

    channel = FakeChannel(on_ack=check_saved)

    consumer.on_message(channel, method(1), None, message("application.created"))

    assert seen == [(1, 1)]
    assert channel.acked == [1]
    assert channel.nacked == []
    assert channel.rejected == []


def test_the_same_event_twice_is_acknowledged_twice_and_stored_once():
    body = message("application.created")
    channel = FakeChannel()

    consumer.on_message(channel, method(1), None, body)
    consumer.on_message(channel, method(2), None, body)

    assert channel.acked == [1, 2]
    assert channel.nacked == []
    assert Notification.objects.count() == 1
    assert ProcessedEvent.objects.count() == 1


@pytest.mark.parametrize(
    "body",
    [
        b"{not json",
        b"[]",
        json.dumps({"name": "application.created"}).encode(),
        message("application.created", data={"request_id": 1}),
        message("application.created", version=2),
        message("application.created", occurred_at="yesterday"),
        message("application.created", event_id="not-a-uuid"),
    ],
)
def test_an_invalid_message_is_rejected_without_requeue(body):
    channel = FakeChannel()

    consumer.on_message(channel, method(1), None, body)

    assert channel.acked == []
    assert channel.nacked == [(1, False)]
    assert not Notification.objects.exists()
    assert not ProcessedEvent.objects.exists()


def test_an_unknown_event_name_is_acknowledged_and_ignored():
    channel = FakeChannel()

    consumer.on_message(channel, method(1), None, message("something.new", data={}))

    assert channel.acked == [1]
    assert channel.nacked == []
    assert not Notification.objects.exists()
    assert not ProcessedEvent.objects.exists()


def test_an_unexpected_failure_is_requeued(monkeypatch):
    def fail(event):
        raise RuntimeError("the database or a recipient rule failed")

    monkeypatch.setattr(consumer, "handle_event", fail)
    channel = FakeChannel()

    consumer.on_message(channel, method(1), None, message("application.created"))

    assert channel.acked == []
    assert channel.nacked == []
    assert channel.rejected == [(1, True)]
    assert not Notification.objects.exists()
    assert not ProcessedEvent.objects.exists()


def test_a_database_error_is_left_unacknowledged_for_a_retry(monkeypatch):
    def fail(event):
        raise DatabaseError("the database is down")

    monkeypatch.setattr(consumer, "handle_event", fail)
    channel = FakeChannel()

    with pytest.raises(DatabaseError):
        consumer.on_message(channel, method(1), None, message("application.created"))

    assert channel.acked == []
    assert channel.nacked == []
    assert channel.rejected == []
    assert not Notification.objects.exists()
    assert not ProcessedEvent.objects.exists()


def test_the_consumer_waits_for_the_database_before_reconnecting():
    database_checks = []
    database_answers = iter([False, False, True])
    connects = []

    def database_ready():
        answer = next(database_answers, True)
        database_checks.append(answer)
        return answer

    def connect(url):
        connects.append(url)
        return next(channels)

    first = ConsumingChannel(None, DatabaseError("the database is down"))
    second = ConsumingChannel(None)
    channels = iter([first, second])
    consumer_loop = consumer.Consumer(
        "amqp://test",
        connect=connect,
        sleep=lambda seconds: None,
        database_ready=database_ready,
    )
    first.owner = consumer_loop
    second.owner = consumer_loop

    consumer_loop.run()

    assert database_checks == [False, False, True]
    assert len(connects) == 2
    assert first.closed
    assert second.closed
    assert second.stop_called


def test_declare_topology_matches_the_broker_definitions():
    channel = TopologyChannel()

    consumer.declare_topology(channel)

    assert channel.exchanges == [
        ("sanaa.events", "topic", True),
        ("sanaa.dlx", "fanout", True),
    ]
    assert channel.queues == [
        ("dead.q", True, {"x-queue-type": "quorum"}),
        (
            "notifications.q",
            True,
            {
                "x-queue-type": "quorum",
                "x-delivery-limit": 3,
                "x-dead-letter-exchange": "sanaa.dlx",
            },
        ),
    ]
    assert channel.bindings == [
        ("dead.q", "sanaa.dlx", ""),
        ("notifications.q", "sanaa.events", "application.*"),
        ("notifications.q", "sanaa.events", "request.completed"),
        ("notifications.q", "sanaa.events", "review.created"),
    ]


def test_connect_sets_prefetch_and_manual_acknowledgements(monkeypatch):
    channel = ConnectingChannel()
    connection = SimpleNamespace(channel=lambda: channel)
    monkeypatch.setattr(consumer.pika, "BlockingConnection", lambda parameters: connection)

    assert consumer.connect("amqp://test") is channel
    assert channel.qos == [10]
    assert channel.consumers == [("notifications.q", consumer.on_message, False)]


def test_the_consumer_reconnects_after_a_lost_connection():
    first = ConsumingChannel(None, pika.exceptions.StreamLostError("connection lost"))
    second = ConsumingChannel(None)
    channels = iter([first, second])
    consumer_loop = consumer.Consumer(
        "amqp://test",
        connect=lambda url: next(channels),
        sleep=lambda seconds: None,
    )
    first.owner = consumer_loop
    second.owner = consumer_loop

    consumer_loop.run()

    assert first.closed
    assert second.closed
    assert second.stop_called


def test_consume_events_needs_rabbitmq_url(settings):
    settings.RABBITMQ_URL = ""

    with pytest.raises(CommandError, match="RABBITMQ_URL"):
        call_command("consume_events")


def test_consume_events_runs_the_consumer_with_the_url(settings, monkeypatch):
    settings.RABBITMQ_URL = "amqp://sanaa:secret@rabbitmq:5672/sanaa"
    calls = []

    class FakeConsumer:
        def __init__(self, url):
            calls.append(("init", url))

        def install_signal_handlers(self):
            calls.append(("signals",))

        def run(self):
            calls.append(("run",))

    command = __import__(
        "apps.notifications.management.commands.consume_events",
        fromlist=["Command"],
    )
    monkeypatch.setattr(command, "Consumer", FakeConsumer)

    call_command("consume_events")

    assert calls == [
        ("init", "amqp://sanaa:secret@rabbitmq:5672/sanaa"),
        ("signals",),
        ("run",),
    ]
