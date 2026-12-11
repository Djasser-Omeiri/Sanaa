"""How jobs announces what happened (M1.3).

publish(name, data) is the only way to send an event. Services never call it directly: they
call publish_on_commit, so an event goes out only once the change is saved, and a failed
action (an error, a rollback) publishes nothing.

Today publish only writes a log line. M4.1 replaces it with the outbox: the event is saved in
the same transaction and a loop sends it to RabbitMQ. The callers do not change.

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

import json
import logging

from django.db import transaction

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


def publish(name: str, data: dict) -> None:
    """Send one event. First version (M1.3): a log line only."""
    if name not in EVENT_NAMES:
        raise ValueError(f"Unknown event: {name}")
    logger.info("event %s %s", name, json.dumps(data, sort_keys=True))


def publish_on_commit(name: str, data: dict) -> None:
    """Publish the event once the current transaction is saved; never if it is rolled back."""
    payload = dict(data)  # a copy: a later change by the caller does not change the event
    # publish is looked up when the transaction commits, so tests can replace it.
    transaction.on_commit(lambda: publish(name, payload))
