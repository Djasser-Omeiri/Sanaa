"""How jobs announces what happened (M1.3, outbox since M4.1).

publish(name, data) is the only way to send an event. The services call it inside the same
transaction.atomic as the change it announces: it checks the data against the event's
contract (M3.5) and writes one OutboxEvent row. The row is saved together with the change, or
rolled back together with it, so a failed action (an error, a rollback) announces nothing.

Nothing here talks to RabbitMQ: the publish_outbox command (the "outbox" container) sends the
rows later (apps/jobs/outbox.py). So a request of a user never fails or waits because RabbitMQ
is down; the rows wait until it is back.

The events and their data (section 5). Only ids and small facts, never personal details:

    application.created       {"request_id", "client_user_id", "worker_user_id"}
        a worker applied to a request (apply_to_request). Tells the client.
    application.confirmed     {"request_id", "client_user_id", "worker_user_id"}
        the client chose this worker (confirm_worker). Tells the worker.
    application.not_selected  {"request_id", "worker_user_id"}
        one per other applicant of the request (confirm_worker). Tells each of them.
    request.completed         {"request_id", "client_user_id", "worker_user_id"}
        the client marked the job as done (complete_request); worker_user_id is the
        confirmed worker. Tells both; the client can now review.
    review.created            {"review_id", "request_id", "worker_user_id", "rating"}
        the client reviewed the confirmed worker (reviews.create_review). Tells the worker,
        and workers recomputes the score from the rating (M4.6).
"""

import logging

from django.db import transaction
from sanaa_common import contracts

from .models import OutboxEvent

logger = logging.getLogger(__name__)

APPLICATION_CREATED = "application.created"
APPLICATION_CONFIRMED = "application.confirmed"
APPLICATION_NOT_SELECTED = "application.not_selected"
REQUEST_COMPLETED = "request.completed"
REVIEW_CREATED = "review.created"

EVENT_NAMES = (
    APPLICATION_CREATED,
    APPLICATION_CONFIRMED,
    APPLICATION_NOT_SELECTED,
    REQUEST_COMPLETED,
    REVIEW_CREATED,
)

# The envelope of section 5. Raise it only with a new contract that the consumers know.
ENVELOPE_VERSION = 1


def publish(name: str, data: dict) -> OutboxEvent:
    """Save one event in the outbox, in the caller's transaction.

    Raises ValueError for an unknown name, jsonschema.ValidationError when the data breaks
    the event's contract, and RuntimeError when called outside transaction.atomic (the row
    must be saved together with the change it announces).
    """
    if name not in EVENT_NAMES:
        raise ValueError(f"Unknown event: {name}")
    contracts.validate_event(name, data)
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("events.publish must be called inside transaction.atomic.")
    event = OutboxEvent.objects.create(name=name, data=dict(data))  # a copy of the data
    logger.info("event %s %s saved in the outbox", event.event_id, name)
    return event


def envelope(event: OutboxEvent) -> dict:
    """The message sent to RabbitMQ (section 5): the same five keys for every event."""
    return {
        "event_id": str(event.event_id),
        "name": event.name,
        "version": ENVELOPE_VERSION,
        "occurred_at": event.occurred_at.isoformat(),
        "data": event.data,
    }
