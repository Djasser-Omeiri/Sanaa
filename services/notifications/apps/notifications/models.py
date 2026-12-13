"""The notifications of a user, and the events already processed (M4.2)."""

from django.db import models


class Notification(models.Model):
    """One event for one user.

    kind is the event name and data is the event data: the notification holds no sentence,
    so the React app can write it in Arabic, French or English (M4.4).
    """

    user_id = models.PositiveBigIntegerField()
    kind = models.CharField(max_length=60)
    data = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["user_id", "-created_at"], name="notif_user_created_idx"),
            models.Index(fields=["user_id", "read_at"], name="notif_user_read_idx"),
        ]

    def __str__(self) -> str:
        state = "read" if self.read_at else "unread"
        return f"Notification {self.pk} {self.kind} for user {self.user_id} ({state})"


class ProcessedEvent(models.Model):
    """The id of an event already stored, so a redelivered event is ignored (M4.2)."""

    event_id = models.UUIDField(unique=True, editable=False)
    received_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"Event {self.event_id} received at {self.received_at:%Y-%m-%d %H:%M}"
