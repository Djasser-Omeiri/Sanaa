"""Reads of the notifications module (M4.3)."""

from django.db.models import QuerySet

from .models import Notification


def list_notifications_for_user(*, user_id: int, unread: bool = False) -> QuerySet[Notification]:
    """One user's notifications, newest first; unread=True keeps the unread ones only."""
    queryset = Notification.objects.filter(user_id=user_id)
    if unread:
        queryset = queryset.filter(read_at__isnull=True)
    return queryset.order_by("-created_at", "-id")


def count_unread_notifications(*, user_id: int) -> int:
    return Notification.objects.filter(user_id=user_id, read_at__isnull=True).count()


def get_notification(
    *, notification_id: int, user_id: int, for_update: bool = False
) -> Notification | None:
    """A notification of this user, or None: another user's id must look like a 404."""
    queryset = Notification.objects.filter(id=notification_id, user_id=user_id)
    if for_update:
        queryset = queryset.select_for_update()
    return queryset.first()
