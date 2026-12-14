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
from collections.abc import Callable
from datetime import datetime

import pika
from django.db import DatabaseError
from django.db import connection as db_connection
from jsonschema import ValidationError
from sanaa_common import contracts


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

    from .models import ProcessedEvent
    from .services import update_score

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
        raise AlreadyProcessed(str(event["event_id"])) from error


def declare_topology(channel) -> None:
    """Declare the exchanges and queues of section 7 step 5; declaring twice is harmless."""
    channel.exchange_declare(exchange=EVENTS_EXCHANGE, exchange_type="topic", durable=True)
    channel.exchange_declare(exchange=DEAD_LETTER_EXCHANGE, exchange_type="fanout", durable=True)
    channel.queue_declare(queue=DEAD_QUEUE, durable=True, arguments={"x-queue-type": "quorum"})
    channel.queue_bind(queue=DEAD_QUEUE, exchange=DEAD_LETTER_EXCHANGE)
    channel.queue_declare(
        queue=WORKERS_QUEUE,
        durable=True,
        arguments={
            "x-queue-type": "quorum",
            "x-delivery-limit": 3,
            "x-dead-letter-exchange": DEAD_LETTER_EXCHANGE,
        },
    )
    for key in ROUTING_KEYS:
        channel.queue_bind(queue=WORKERS_QUEUE, exchange=EVENTS_EXCHANGE, routing_key=key)


def on_message(channel, method, _properties, body) -> None:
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
    logger.info("applied event %s %s", event["event_id"], event["name"])


def connect(url: str):
    connection = pika.BlockingConnection(pika.URLParameters(url))
    channel = connection.channel()
    declare_topology(channel)
    channel.basic_qos(prefetch_count=PREFETCH)
    channel.basic_consume(queue=WORKERS_QUEUE, on_message_callback=on_message, auto_ack=False)
    return channel


class Consumer:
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
        if self.stopping:
            return
        logger.info("stopping the workers consumer")
        self.stopping = True
        if self.channel is not None:
            try:
                self.channel.connection.add_callback_threadsafe(self.channel.stop_consuming)
            except Exception:
                pass

    def install_signal_handlers(self) -> None:
        signal.signal(signal.SIGTERM, self.stop)
        signal.signal(signal.SIGINT, self.stop)

    def wait(self, seconds: float) -> None:
        step = 0.2
        while seconds > 0 and not self.stopping:
            self.sleep(min(step, seconds))
            seconds -= step

    def wait_for_database(self) -> None:
        while not self.stopping and not self.database_ready():
            logger.warning(
                "the database is not ready. The message stays in %s; retrying in %s s.",
                WORKERS_QUEUE,
                RECONNECT_SECONDS,
            )
            self.wait(RECONNECT_SECONDS)

    def recover(self, error: Exception) -> None:
        logger.warning(
            "the workers consumer lost the broker or the database (%s: %s). Reconnecting in %s s.",
            type(error).__name__,
            error or "no details",
            RECONNECT_SECONDS,
        )
        db_connection.close()
        if isinstance(error, DatabaseError):
            self.wait_for_database()
        else:
            self.wait(RECONNECT_SECONDS)

    def run(self, *, once: bool = False) -> None:
        logger.info("workers consumer started")
        try:
            while not self.stopping:
                try:
                    self.channel = (self.connect or connect)(self.url)
                    logger.info("connected to RabbitMQ")
                    if once:
                        self.channel.connection.process_data_events(time_limit=0)
                        if not self.channel._consumer_infos:  # pragma: no cover - defensive
                            return
                        method, properties, body = self.channel.basic_get(WORKERS_QUEUE)
                        if method is not None:
                            on_message(self.channel, method, properties, body)
                        return
                    self.channel.start_consuming()
                except (pika.exceptions.AMQPError, OSError, DatabaseError) as error:
                    if self.stopping:
                        break
                    self.recover(error)
                finally:
                    if self.channel is not None:
                        try:
                            if self.channel.is_open:
                                self.channel.close()
                        except Exception:
                            pass
                        try:
                            if self.channel.connection.is_open:
                                self.channel.connection.close()
                        except Exception:
                            pass
                        self.channel = None
                if once:
                    break
        finally:
            logger.info("workers consumer stopped")
