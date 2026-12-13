"""The relay of the outbox (M4.1, section 7 step 4): sends the saved events to RabbitMQ.

It runs alone, in the "outbox" container (manage.py publish_outbox), never inside a request
of a user. Every second it reads the unsent OutboxEvent rows in id order, 50 at a time, and
for each one:

1. publishes the envelope to the topic exchange sanaa.events, with the event name as the
   routing key, as a persistent message, and waits for RabbitMQ to confirm it
   (confirm_delivery: basic_publish fails if RabbitMQ did not store the message);
2. only then sets sent_at.

If anything fails (RabbitMQ stopped, the network, the database), it logs the error, waits two
seconds, reconnects and tries again: the row stays unsent, so nothing is lost. A crash between
1 and 2 sends the same event twice. That is allowed: delivery is "at least once", and the
consumers ignore an event_id they have already seen (M4.2).
"""

from __future__ import annotations

import json
import logging
import signal
import time
from collections.abc import Callable

import pika
from django.db import DatabaseError
from django.db import connection as db_connection
from django.utils import timezone

from .events import envelope
from .models import OutboxEvent

logger = logging.getLogger(__name__)

EXCHANGE = "sanaa.events"
BATCH_SIZE = 50
RETRY_SECONDS = 2  # after an error
IDLE_SECONDS = 1  # when there is nothing to send


def connect(url: str):
    """Open a connection and a confirmed channel, and declare the exchange (only that)."""
    connection = pika.BlockingConnection(pika.URLParameters(url))
    channel = connection.channel()
    channel.confirm_delivery()
    channel.exchange_declare(exchange=EXCHANGE, exchange_type="topic", durable=True)
    return channel


def send_one(channel, event: OutboxEvent) -> None:
    """Publish one event and wait for RabbitMQ's confirmation (raises if it is refused)."""
    channel.basic_publish(
        exchange=EXCHANGE,
        routing_key=event.name,
        body=json.dumps(envelope(event)),
        properties=pika.BasicProperties(
            delivery_mode=pika.DeliveryMode.Persistent,  # kept on disk by RabbitMQ
            content_type="application/json",
            message_id=str(event.event_id),
            type=event.name,
        ),
        # No queue bound to the routing key: RabbitMQ refuses it instead of dropping it, so
        # the row stays unsent until the queues of infra/rabbitmq/definitions.json exist.
        mandatory=True,
    )


def send_batch(
    channel, *, batch_size: int = BATCH_SIZE, should_stop: Callable[[], bool] = lambda: False
) -> int:
    """Send up to batch_size unsent events, oldest first. Returns how many were sent."""
    sent = 0
    for event in OutboxEvent.objects.filter(sent_at__isnull=True).order_by("id")[:batch_size]:
        if should_stop():
            break
        send_one(channel, event)  # raises on any failure: the row stays unsent
        OutboxEvent.objects.filter(pk=event.pk).update(sent_at=timezone.now())
        logger.info("sent event %s %s (outbox row %s)", event.event_id, event.name, event.pk)
        sent += 1
    return sent


class Relay:
    """The publish loop, with its connection, retries and clean stop.

    connect and sleep can be replaced, so the tests run it with a fake channel and no clock.
    """

    def __init__(
        self,
        url: str,
        *,
        connect: Callable | None = None,
        sleep: Callable[[float], None] = time.sleep,
        batch_size: int = BATCH_SIZE,
    ):
        self.url = url
        self.connect = connect  # None: the real connect() above
        self.sleep = sleep
        self.batch_size = batch_size
        self.channel = None
        self.stopping = False

    # ---- stopping ----
    def stop(self, *_args) -> None:
        """Ask the loop to stop after the current event (SIGTERM, SIGINT or a test)."""
        if not self.stopping:
            logger.info("stopping the outbox relay")
        self.stopping = True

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

    # ---- the loop ----
    def run(self, *, once: bool = False) -> None:
        """Send events until stopped. once=True: send everything waiting, then return
        (an error is raised instead of retried)."""
        logger.info("outbox relay started")
        try:
            while not self.stopping:
                try:
                    if self.channel is None:
                        self.channel = (self.connect or connect)(self.url)
                        logger.info("connected to RabbitMQ")
                    sent = send_batch(
                        self.channel,
                        batch_size=self.batch_size,
                        should_stop=lambda: self.stopping,
                    )
                except (pika.exceptions.AMQPError, OSError, DatabaseError) as error:
                    if once:
                        raise
                    self.recover(error)
                    continue
                if once and sent < self.batch_size:
                    return
                if sent == 0:
                    self.wait(IDLE_SECONDS)
        finally:
            self.close()
            logger.info("outbox relay stopped")

    def recover(self, error: Exception) -> None:
        """Log, drop the connections, wait two seconds; the next loop reconnects."""
        logger.warning(
            "cannot send the events (%s: %s). They wait in the outbox; retrying in %s s.",
            type(error).__name__,
            error or "no details",
            RETRY_SECONDS,
        )
        self.close()
        if isinstance(error, DatabaseError):
            db_connection.close()  # Django opens a new database connection on the next query
        self.wait(RETRY_SECONDS)

    def close(self) -> None:
        if self.channel is None:
            return
        try:
            self.channel.connection.close()
        except Exception:  # noqa: BLE001 - already broken: nothing more to do
            pass
        self.channel = None
