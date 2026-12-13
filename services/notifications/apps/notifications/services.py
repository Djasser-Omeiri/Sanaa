"""What the notifications service writes for an event (M4.2).

The mapping is the one of section 5 of the plan:

    application.created       -> the client
    application.confirmed     -> the worker
    application.not_selected  -> the worker
    request.completed         -> the client and the worker
    review.created            -> the worker

The event id and its notifications are saved in ONE transaction (handle_event), so an event
is either fully processed or not processed at all.
"""

from __future__ import annotations

import uuid

from django.db import transaction

from .models import Notification, ProcessedEvent


class AlreadyProcessed(Exception):
    """The event_id is already in ProcessedEvent: a redelivery, safe to acknowledge."""


class UnknownEvent(ValueError):
    """The message carries an event name this service does not know."""

    def __init__(self, name: str):
        self.name = name
        super().__init__(f"Unknown event: {name}")


def recipients(name: str, data: dict) -> list[int]:
    """The user ids that must receive a notification for this event."""
    if name == "application.created":
        users = [data["client_user_id"]]
    elif name in {"application.confirmed", "application.not_selected", "review.created"}:
        users = [data["worker_user_id"]]
    elif name == "request.completed":
        users = [data["client_user_id"], data["worker_user_id"]]
    else:
        raise UnknownEvent(name)
    return list(dict.fromkeys(users))


def create_notifications(name: str, data: dict) -> list[Notification]:
    """Create one notification per right user, without a sentence (the React app writes it)."""
    return Notification.objects.bulk_create(
        [
            Notification(user_id=user_id, kind=name, data=dict(data))
            for user_id in recipients(name, data)
        ]
    )


@transaction.atomic
def handle_event(event: dict) -> None:
    """Save the event id and its notifications together, or save nothing.

    Raises AlreadyProcessed for a repeated event: the consumer then acknowledges it without
    writing anything. Any other exception rolls the transaction back, and the consumer nacks
    the message so RabbitMQ delivers it again.
    """
    event_id = uuid.UUID(str(event["event_id"]))
    _, created = ProcessedEvent.objects.get_or_create(event_id=event_id)
    if not created:
        raise AlreadyProcessed(str(event_id))
    create_notifications(event["name"], event["data"])
