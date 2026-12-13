"""The RabbitMQ consumer of the notifications service (M4.2).

It reads notifications.q with a manual acknowledgement:

1. parse the JSON envelope and check the event against its contract (M3.5);
2. handle_event saves the event_id and the notifications in one database transaction;
3. acknowledge only after that transaction committed. A redelivered event_id is ignored;
4. an invalid message is rejected without requeue and an unexpected failure is rejected with
   requeue (basic.reject: RabbitMQ 4.3+ does not count basic.nack with requeue towards the
   delivery limit). A DatabaseError is not rejected: it is raised so the message stays
   unacknowledged, and the consumer waits for the database before reconnecting, because a
   closed connection also counts as a delivery attempt. A message that keeps failing reaches
   dead.q through the delivery limit and sanaa.dlx.

Unknown event names are acknowledged and logged: this service may receive a new event before
its code knows it. The queue is declared here too, so the consumer can start before the
definitions of the broker (the same topology is in infra/rabbitmq/definitions.json).
"""

from __future__ import annotations

import json
import logging
import signal
import time
import uuid
from collections.abc import Callable
from datetime import datetime

import pika
from django.db import DatabaseError
from django.db import connection as db_connection
from jsonschema import ValidationError
from sanaa_common import contracts

from .services import (
    AlreadyProcessed,
    UnknownEvent,
    create_notifications,
    handle_event,
)

logger = logging.getLogger(__name__)

EVENTS_EXCHANGE = "sanaa.events"
DEAD_LETTER_EXCHANGE = "sanaa.dlx"
DEAD_QUEUE = "dead.q"
NOTIFICATIONS_QUEUE = "notifications.q"
ROUTING_KEYS = ("application.*", "request.completed", "review.created")
PREFETCH = 10
RECONNECT_SECONDS = 2
ENVELOPE_VERSION = 1
MAX_EVENT_NAME = 60


class InvalidEvent(ValueError):
    """The message is not a valid envelope or its data breaks the event contract."""


def decode_event(body) -> dict:
    """Return the envelope, or raise InvalidEvent / UnknownEvent.

    Only a valid JSON object with the five envelope keys and valid event data is accepted.
    Unknown event names are separated from invalid data, because the consumer ignores them
    instead of rejecting the message.
    """
    try:
        text = body.decode("utf-8") if isinstance(body, (bytes, bytearray)) else body
        event = json.loads(text)
    except (TypeError, ValueError, UnicodeDecodeError) as error:
        raise InvalidEvent("the message is not JSON") from error

    if not isinstance(event, dict):
        raise InvalidEvent("the event is not a JSON object")

    try:
        raw_id = event["event_id"]
        name = event["name"]
        version = event["version"]
        occurred_at = event["occurred_at"]
        data = event["data"]
    except KeyError as error:
        raise InvalidEvent(f"missing envelope key: {error.args[0]}") from error

    if not isinstance(raw_id, str):
        raise InvalidEvent("event_id must be a string")
    try:
        uuid.UUID(raw_id)
    except ValueError as error:
        raise InvalidEvent("event_id must be a UUID") from error

    if not isinstance(name, str) or not name or len(name) > MAX_EVENT_NAME:
        raise InvalidEvent("name must be a non-empty string of at most 60 characters")
    if type(version) is not int or version != ENVELOPE_VERSION:
        raise InvalidEvent(f"unsupported envelope version: {version!r}")
    if not isinstance(occurred_at, str):
        raise InvalidEvent("occurred_at must be a string")
    try:
        occurred = datetime.fromisoformat(occurred_at)
    except ValueError as error:
        raise InvalidEvent("occurred_at must be an ISO 8601 date and time") from error
    if occurred.tzinfo is None:
        raise InvalidEvent("occurred_at must include its timezone")
    if not isinstance(data, dict):
        raise InvalidEvent("data must be a JSON object")

    if name not in contracts.EVENTS:
        raise UnknownEvent(name)
    try:
        contracts.validate_event(name, data)
    except ValidationError as error:
        raise InvalidEvent(f"the data of {name} breaks its contract: {error.message}") from error

    return event


def database_is_ready() -> bool:
    """Return True once Django can open a database connection again."""
    db_connection.close()
    try:
        db_connection.ensure_connection()
    except DatabaseError:
        return False
    return True


def declare_topology(channel) -> None:
    """Declare the exchanges and queues of section 7 step 5; declaring twice is harmless."""
    channel.exchange_declare(exchange=EVENTS_EXCHANGE, exchange_type="topic", durable=True)
    channel.exchange_declare(exchange=DEAD_LETTER_EXCHANGE, exchange_type="fanout", durable=True)
    channel.queue_declare(
        queue=DEAD_QUEUE,
        durable=True,
        arguments={"x-queue-type": "quorum"},
    )
    channel.queue_bind(queue=DEAD_QUEUE, exchange=DEAD_LETTER_EXCHANGE)
    channel.queue_declare(
        queue=NOTIFICATIONS_QUEUE,
        durable=True,
        arguments={
            "x-queue-type": "quorum",
            "x-delivery-limit": 3,
            "x-dead-letter-exchange": DEAD_LETTER_EXCHANGE,
        },
    )
    for key in ROUTING_KEYS:
        channel.queue_bind(queue=NOTIFICATIONS_QUEUE, exchange=EVENTS_EXCHANGE, routing_key=key)


def on_message(channel, method, _properties, body) -> None:
    """Handle one delivery: ack only after the save, nack to retry or to dead-letter."""
    delivery_tag = method.delivery_tag
    try:
        event = decode_event(body)
    except UnknownEvent as error:
        logger.warning("ignoring unknown event %s", error.name)
        channel.basic_ack(delivery_tag)
        return
    except InvalidEvent as error:
        logger.warning("rejecting an invalid message: %s", error)
        channel.basic_nack(delivery_tag, requeue=False)
        return

    try:
        handle_event(event)
    except AlreadyProcessed:
        logger.info("event %s was already processed", event["event_id"])
    except DatabaseError:
        # Do not spend a delivery attempt while the database is down: close the connection,
        # wait for the database in recover(), and let RabbitMQ redeliver afterwards.
        raise
    except Exception:  # noqa: BLE001 - any other failure must leave the message for a retry
        logger.exception("event %s failed", event.get("event_id"))
        # basic.reject, not basic.nack: since RabbitMQ 4.3, a nack with requeue=True does not
        # increment the delivery-count of a quorum queue, so it would never reach the limit.
        channel.basic_reject(delivery_tag, requeue=True)
        return

    channel.basic_ack(delivery_tag)
    logger.info("stored event %s %s", event["event_id"], event["name"])


def connect(url: str):
    """Open a connection, declare the topology, set prefetch, and start the consumer."""
    connection = pika.BlockingConnection(pika.URLParameters(url))
    channel = connection.channel()
    declare_topology(channel)
    channel.basic_qos(prefetch_count=PREFETCH)
    channel.basic_consume(
        queue=NOTIFICATIONS_QUEUE,
        on_message_callback=on_message,
        auto_ack=False,
    )
    return channel


class Consumer:
    """The consume loop with reconnects and a clean stop.

    connect and sleep can be replaced, so the tests run it without RabbitMQ or a clock.
    """

    def __init__(
        self,
        url: str,
        *,
        connect: Callable | None = None,
        sleep: Callable[[float], None] = time.sleep,
        database_ready: Callable[[], bool] | None = None,
    ):
        self.url = url
        self.connect = connect
        self.sleep = sleep
        self.database_ready = database_ready or database_is_ready
        self.channel = None
        self.stopping = False

    def stop(self, *_args) -> None:
        """Ask the loop to stop (SIGTERM, SIGINT or a test) and wake start_consuming."""
        if self.stopping:
            return
        logger.info("stopping the notifications consumer")
        self.stopping = True
        if self.channel is not None:
            try:
                self.channel.connection.add_callback_threadsafe(self.channel.stop_consuming)
            except Exception:  # noqa: BLE001 - a broken connection is closing anyway
                pass

    def install_signal_handlers(self) -> None:
        """docker compose stop sends SIGTERM; Ctrl+C sends SIGINT."""
        signal.signal(signal.SIGTERM, self.stop)
        signal.signal(signal.SIGINT, self.stop)

    def wait(self, seconds: float) -> None:
        """Sleep in small steps, so a stop is seen at once."""
        step = 0.2
        while seconds > 0 and not self.stopping:
            self.sleep(min(step, seconds))
            seconds -= step

    def run(self) -> None:
        """Consume until stopped; reconnect after a connection or database error."""
        logger.info("notifications consumer started")
        try:
            while not self.stopping:
                try:
                    if self.channel is None:
                        self.channel = (self.connect or connect)(self.url)
                        logger.info("connected to RabbitMQ")
                    self.channel.start_consuming()
                except (pika.exceptions.AMQPError, OSError, DatabaseError) as error:
                    self.recover(error)
                    continue
                if self.stopping:
                    break
                # start_consuming returned unexpectedly: treat it like a lost connection.
                logger.warning("the consumer stopped unexpectedly; reconnecting")
                self.close()
                self.wait(RECONNECT_SECONDS)
        finally:
            self.close()
            logger.info("notifications consumer stopped")

    def recover(self, error: Exception) -> None:
        """Log, drop the connections, wait, then let the loop reconnect."""
        logger.warning(
            "cannot consume the events (%s: %s). Retrying in %s s.",
            type(error).__name__,
            error or "no details",
            RECONNECT_SECONDS,
        )
        self.close()
        if isinstance(error, DatabaseError):
            self.wait_for_database()
        self.wait(RECONNECT_SECONDS)

    def wait_for_database(self) -> None:
        """Wait here, not in a reconnect loop: a closed connection uses a delivery attempt."""
        while not self.stopping:
            if self.database_ready():
                logger.info("notifications database is available")
                return
            logger.warning(
                "notifications database is unavailable; not reconnecting to RabbitMQ yet"
            )
            self.wait(RECONNECT_SECONDS)

    def close(self) -> None:
        if self.channel is None:
            return
        try:
            self.channel.connection.close()
        except Exception:  # noqa: BLE001 - already broken: nothing more to do
            pass
        self.channel = None


__all__ = [
    "Consumer",
    "InvalidEvent",
    "UnknownEvent",
    "connect",
    "create_notifications",
    "database_is_ready",
    "declare_topology",
    "decode_event",
    "on_message",
    "handle_event",
]
