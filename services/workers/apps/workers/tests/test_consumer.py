"""M4.6: the workers consumer applies review.created and ignores duplicates."""

import json
import uuid
from types import SimpleNamespace

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError
from sanaa_common import contracts

from apps.workers import consumer
from apps.workers.models import ProcessedEvent, WorkerProfile

pytestmark = pytest.mark.django_db


class FakeChannel:
    def __init__(self):
        self.acked = []
        self.nacked = []
        self.rejected = []
        self.closed = False
        self.connection = SimpleNamespace(
            close=self._close,
            add_callback_threadsafe=lambda callback: callback(),
        )

    def _close(self):
        self.closed = True

    def basic_ack(self, delivery_tag):
        self.acked.append(delivery_tag)

    def basic_nack(self, delivery_tag, requeue):
        self.nacked.append((delivery_tag, requeue))

    def basic_reject(self, delivery_tag, requeue):
        self.rejected.append((delivery_tag, requeue))


class TopologyChannel:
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
    def __init__(self):
        super().__init__()
        self.qos = []
        self.consumers = []

    def basic_qos(self, *, prefetch_count):
        self.qos.append(prefetch_count)

    def basic_consume(self, *, queue, on_message_callback, auto_ack):
        self.consumers.append((queue, on_message_callback, auto_ack))


class ConsumingChannel(FakeChannel):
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


def message(name: str = "review.created", data=None, *, event_id=None, **fields) -> bytes:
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


def make_profile(user_id: int) -> WorkerProfile:
    return WorkerProfile.objects.create(
        user_id=user_id,
        base_latitude="36.700000",
        base_longitude="3.200000",
        search_radius_km=10,
    )


def test_review_created_updates_the_score_once():
    profile = make_profile(3)
    channel = FakeChannel()
    body = message(data={"review_id": 1, "request_id": 12, "worker_user_id": 3, "rating": 4})

    consumer.on_message(channel, method(1), None, body)
    consumer.on_message(channel, method(2), None, body)

    profile.refresh_from_db()
    assert (profile.score, profile.review_count) == (4.0, 1)
    assert channel.acked == [1, 2]
    assert ProcessedEvent.objects.count() == 1


def test_review_created_uses_the_weighted_average():
    profile = make_profile(3)
    channel = FakeChannel()
    for rating in (5, 2):
        body = message(
            data={
                "review_id": rating,
                "request_id": rating,
                "worker_user_id": 3,
                "rating": rating,
            }
        )
        consumer.on_message(channel, method(rating), None, body)

    profile.refresh_from_db()
    assert profile.score == pytest.approx(3.5)
    assert profile.review_count == 2


def test_unknown_worker_is_acked_and_logged(caplog):
    channel = FakeChannel()
    caplog.set_level("WARNING")

    consumer.on_message(
        channel,
        method(1),
        None,
        message(data={"review_id": 1, "request_id": 12, "worker_user_id": 999, "rating": 4}),
    )

    assert channel.acked == [1]
    assert ProcessedEvent.objects.count() == 1
    assert not WorkerProfile.objects.filter(user_id=999).exists()
    assert any("not found" in record.message for record in caplog.records)


def test_an_invalid_message_is_rejected_without_requeue():
    channel = FakeChannel()
    consumer.on_message(channel, method(1), None, b"{bad")
    assert channel.nacked == [(1, False)]


def test_an_unknown_event_name_is_acked_and_ignored():
    channel = FakeChannel()
    body = message("application.created", data=contracts.examples("application.created")[0])
    consumer.on_message(channel, method(1), None, body)
    assert channel.acked == [1]
    assert not ProcessedEvent.objects.exists()


def test_a_database_error_is_left_unacknowledged(monkeypatch):
    def fail(event):
        raise DatabaseError("down")

    monkeypatch.setattr(consumer, "handle_event", fail)
    channel = FakeChannel()
    with pytest.raises(DatabaseError):
        consumer.on_message(channel, method(1), None, message())
    assert channel.acked == []
    assert channel.nacked == []
    assert channel.rejected == []


def test_declare_topology_binds_only_review_created():
    channel = TopologyChannel()
    consumer.declare_topology(channel)
    assert channel.queues[1][0] == "workers.q"
    assert channel.bindings == [
        ("dead.q", "sanaa.dlx", ""),
        ("workers.q", "sanaa.events", "review.created"),
    ]


def test_connect_sets_prefetch_and_manual_ack(monkeypatch):
    channel = ConnectingChannel()
    connection = SimpleNamespace(channel=lambda: channel)
    monkeypatch.setattr(consumer.pika, "BlockingConnection", lambda parameters: connection)
    assert consumer.connect("amqp://test") == (connection, channel)
    assert channel.qos == [10]


def test_consume_events_needs_rabbitmq_url(settings):
    settings.RABBITMQ_URL = ""
    with pytest.raises(CommandError, match="RABBITMQ_URL"):
        call_command("consume_events")


def test_the_consumer_waits_for_the_database_before_reconnecting(monkeypatch):
    database_checks = []
    database_answers = iter([False, False, True])
    sleeps = []

    def database_ready():
        answer = next(database_answers, True)
        database_checks.append(answer)
        return answer

    monkeypatch.setattr(consumer, "database_is_ready", database_ready)
    monkeypatch.setattr(consumer.time, "sleep", lambda seconds: sleeps.append(seconds))

    consumer.wait_for_database()

    assert database_checks == [False, False, True]
    assert sleeps == [consumer.RECONNECT_SECONDS, consumer.RECONNECT_SECONDS]


def test_an_unknown_event_name_is_acked_before_validation():
    channel = FakeChannel()
    body = message("totally.unknown", data={})

    consumer.on_message(channel, method(1), None, body)

    assert channel.acked == [1]
    assert channel.nacked == []
    assert not ProcessedEvent.objects.exists()
