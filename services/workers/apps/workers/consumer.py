"""The RabbitMQ consumer of the workers service (M4.6).

It reads workers.q and updates the score of the worker only when a review.created event is
delivered. The score is applied and the event_id is remembered in one transaction, so the
same event delivered twice counts once.

The queue is bound to review.created (infra/rabbitmq/definitions.json). An invalid message
is rejected without requeue. A database failure is not rejected: the message stays
unacknowledged and the consumer waits for the database before reconnecting, so a database
outage does not spend delivery attempts (same rule as M4.2). A missing worker is acked and
logged, so a bad id is not retried forever.
"""

from __future__ import annotations

import json
import logging
import signal
import time
import uuid
from datetime import datetime

import pika
from django.db import DatabaseError
from django.db import connection as db_connection
from jsonschema import ValidationError
from sanaa_common import contracts

from apps.workers.models import ProcessedEvent
from apps.workers.services import update_score


class InvalidEvent(ValueError):
    """The message is not a valid envelope or its data breaks the event contract."""


class UnknownEvent(ValueError):
    def __init__(self, name: str):
        super().__init__(name)
        self.name = name


ENVELOPE_VERSION = 1
MAX_EVENT_NAME = 60


def decode_event(body) -> dict:
    try:
        text = body.decode("utf-8") if isinstance(body, (bytes, bytearray)) else body
        event = json.loads(text)
    except (TypeError, ValueError, UnicodeDecodeError) as error:
        raise InvalidEvent("the message is not JSON") from error

    if not isinstance(event, dict):
        raise InvalidEvent("the event is not a JSON object")

    try:
        name = event["name"]
        version = event["version"]
        event_id = uuid.UUID(str(event["event_id"]))
        occurred_at = datetime.fromisoformat(str(event["occurred_at"]).replace("Z", "+00:00"))
        data = event["data"]
    except (KeyError, TypeError, ValueError) as error:
        raise InvalidEvent("the event is missing a valid field") from error

    if not isinstance(name, str) or not name or len(name) > MAX_EVENT_NAME:
        raise InvalidEvent("the event name is not valid")
    if version != ENVELOPE_VERSION:
        raise InvalidEvent(f"unsupported event version: {version!r}")
    if not isinstance(data, dict):
        raise InvalidEvent("the event data is not a JSON object")

    event["event_id"] = str(event_id)
    event["occurred_at"] = occurred_at.isoformat()
    event["version"] = int(version)

    try:
        contracts.validate_event(name, data)
    except ValidationError as error:
        raise InvalidEvent(f"the data of {name} breaks its contract: {error.message}") from error

    return event


def database_is_ready() -> bool:
    db_connection.close()
    try:
        db_connection.ensure_connection()
    except DatabaseError:
        return False
    return True


logger = logging.getLogger(__name__)

EVENTS_EXCHANGE = "sanaa.events"
DEAD_LETTER_EXCHANGE = "sanaa.dlx"
DEAD_QUEUE = "dead.q"
WORKERS_QUEUE = "workers.q"
ROUTING_KEYS = ("review.created",)
PREFETCH = 10
RECONNECT_SECONDS = 2


class AlreadyProcessed(Exception):
    def __init__(self, event_id: str):
        super().__init__(event_id)
        self.event_id = event_id


def apply_review_created(event: dict) -> None:
    """Apply one review.created event once (same transaction as the event id)."""
    from sanaa_common.exceptions import NotFound

    data = event["data"]
    try:
        update_score(user_id=data["worker_user_id"], rating=data["rating"])
    except NotFound:
        logger.warning(
            "review.created %s: worker %s not found",
            event["event_id"],
            data["worker_user_id"],
        )
    ProcessedEvent.objects.create(event_id=event["event_id"])


def handle_event(event: dict) -> None:
    if event["name"] != "review.created":
        raise UnknownEvent(event["name"])
    from django.db import IntegrityError, transaction

    try:
        with transaction.atomic():
            apply_review_created(event)
    except IntegrityError as error:
        raise AlreadyProcessed(event["event_id"]) from error


def declare_topology(channel) -> None:
    channel.exchange_declare(exchange=EVENTS_EXCHANGE, exchange_type="topic", durable=True)
    channel.exchange_declare(exchange=DEAD_LETTER_EXCHANGE, exchange_type="fanout", durable=True)
    channel.queue_declare(queue=DEAD_QUEUE, durable=True, arguments={})
    channel.queue_bind(queue=DEAD_QUEUE, exchange=DEAD_LETTER_EXCHANGE)
    channel.queue_declare(
        queue=WORKERS_QUEUE,
        durable=True,
        arguments={
            "x-dead-letter-exchange": DEAD_LETTER_EXCHANGE,
            "x-delivery-limit": 5,
        },
    )
    for routing_key in ROUTING_KEYS:
        channel.queue_bind(queue=WORKERS_QUEUE, exchange=EVENTS_EXCHANGE, routing_key=routing_key)


def connect(rabbitmq_url: str) -> tuple[pika.BlockingConnection, object]:
    connection = pika.BlockingConnection(pika.URLParameters(rabbitmq_url))
    channel = connection.channel()
    declare_topology(channel)
    channel.basic_qos(prefetch_count=PREFETCH)
    return connection, channel


def on_message(channel, method, _properties, body) -> None:
    delivery_tag = method.delivery_tag
    try:
        event = decode_event(body)
    except InvalidEvent as error:
        logger.warning("rejecting invalid message: %s", error)
        channel.basic_nack(delivery_tag, requeue=False)
        return

    logger.info("event %s received (%s)", event["event_id"], event["name"])
    try:
        handle_event(event)
    except UnknownEvent as error:
        logger.warning("ignoring unknown event %s", error.name)
        channel.basic_ack(delivery_tag)
        return
    except AlreadyProcessed:
        logger.info("event %s was already processed", event["event_id"])
    except DatabaseError:
        raise
    except Exception:
        logger.exception("event %s failed", event.get("event_id"))
        channel.basic_reject(delivery_tag, requeue=True)
        return

    channel.basic_ack(delivery_tag)


def wait_for_database() -> None:
    while not database_is_ready():
        logger.warning(
            "the database is not ready, waiting %s s before the workers consumer starts",
            RECONNECT_SECONDS,
        )
        time.sleep(RECONNECT_SECONDS)


def run(rabbitmq_url: str) -> None:
    connection = None
    stopping = False

    def stop(_signal_number=None, _frame=None) -> None:
        nonlocal stopping
        if stopping:
            return
        stopping = True
        logger.info("stopping the workers consumer")
        if connection and connection.is_open:

            def _stop() -> None:
                try:
                    if connection.is_open:
                        connection.channel().stop_consuming()
                except Exception:
                    logger.debug("workers consumer channel was already closing")

            connection.add_callback_threadsafe(_stop)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    logger.info("workers consumer started")

    while not stopping:
        try:
            wait_for_database()
            connection, channel = connect(rabbitmq_url)
            logger.info("connected to RabbitMQ")
            channel.basic_consume(
                queue=WORKERS_QUEUE,
                on_message_callback=on_message,
                auto_ack=False,
            )
            channel.start_consuming()
        except DatabaseError as error:
            if stopping:
                break
            logger.warning(
                "the workers consumer lost the broker or the database (%s). Reconnecting in %s s.",
                error,
                RECONNECT_SECONDS,
            )
        except Exception as error:
            if stopping:
                break
            logger.warning(
                "the workers consumer lost the broker or the database (%s). Reconnecting in %s s.",
                error,
                RECONNECT_SECONDS,
            )
        finally:
            try:
                if connection and connection.is_open:
                    connection.close()
            except Exception:
                logger.debug("workers consumer connection was already closed")

        if not stopping:
            time.sleep(RECONNECT_SECONDS)

    logger.info("workers consumer stopped")
