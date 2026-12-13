from django.urls import path

from . import apis

urlpatterns = [
    path("notifications", apis.NotificationListApi.as_view(), name="notification-list"),
    path(
        "notifications/unread-count",
        apis.UnreadCountApi.as_view(),
        name="notification-unread-count",
    ),
    path(
        "notifications/read-all",
        apis.ReadAllApi.as_view(),
        name="notification-read-all",
    ),
    path(
        "notifications/<int:notification_id>/read",
        apis.ReadNotificationApi.as_view(),
        name="notification-read",
    ),
]
