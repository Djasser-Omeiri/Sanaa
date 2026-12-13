"""M4.3: a user reads and marks only their own notifications."""

import pytest
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from sanaa_common.testing import auth_header

from apps.notifications.models import Notification

pytestmark = pytest.mark.django_db


def login(api_client, user_id: int, roles=("client",)):
    api_client.credentials(**auth_header(user_id, list(roles)))


def make_notification(user_id: int, *, kind="application.created", read=False, data=None):
    notification = Notification.objects.create(
        user_id=user_id,
        kind=kind,
        data=data or {"request_id": 1, "client_user_id": user_id},
    )
    if read:
        Notification.objects.filter(id=notification.id).update(read_at=timezone.now())
        notification.refresh_from_db()
    return notification


def test_a_user_sees_only_own_notifications_newest_first(api_client):
    first = make_notification(7, kind="application.created")
    second = make_notification(7, kind="request.completed")
    make_notification(8)

    login(api_client, 7, roles=[])  # no role required, only a valid token

    response = api_client.get(reverse("notification-list"))

    assert response.status_code == 200
    assert response.data["count"] == 2
    assert [row["id"] for row in response.data["results"]] == [second.id, first.id]
    assert set(response.data["results"][0]) == {
        "id",
        "kind",
        "data",
        "created_at",
        "read_at",
    }
    assert response.data["results"][0]["read_at"] is None


def test_the_list_is_paginated_and_filters_unread(api_client):
    unread = [make_notification(7) for _ in range(2)]
    read = make_notification(7, read=True)
    make_notification(8, read=True)

    login(api_client, 7)

    page = api_client.get(reverse("notification-list"), {"limit": 2})
    assert page.status_code == 200
    assert page.data["count"] == 3
    assert len(page.data["results"]) == 2
    assert page.data["next"] is not None

    unread_page = api_client.get(reverse("notification-list"), {"unread": "true", "limit": 10})
    assert unread_page.status_code == 200
    assert unread_page.data["count"] == 2
    assert {row["id"] for row in unread_page.data["results"]} == {row.id for row in unread}
    assert all(row["read_at"] is None for row in unread_page.data["results"])
    assert read.id not in {row["id"] for row in unread_page.data["results"]}

    assert api_client.get(reverse("notification-list"), {"unread": "maybe"}).status_code == 400


def test_unread_count_is_for_the_connected_user(api_client):
    make_notification(7)
    make_notification(7)
    make_notification(7, read=True)
    make_notification(8)

    login(api_client, 7)

    response = api_client.get(reverse("notification-unread-count"))

    assert response.status_code == 200
    assert response.data == {"count": 2}


def test_marking_read_sets_read_at_once(api_client):
    notification = make_notification(7)
    login(api_client, 7)

    first = api_client.post(
        reverse("notification-read", kwargs={"notification_id": notification.id})
    )
    assert first.status_code == 200
    assert first.data["read_at"] is not None
    read_at = first.data["read_at"]

    second = api_client.post(
        reverse("notification-read", kwargs={"notification_id": notification.id})
    )
    assert second.status_code == 200
    assert second.data["read_at"] == read_at
    notification.refresh_from_db()
    assert notification.read_at == parse_datetime(read_at)


def test_another_users_notification_is_a_404(api_client):
    notification = make_notification(8)
    login(api_client, 7)

    response = api_client.post(
        reverse("notification-read", kwargs={"notification_id": notification.id})
    )

    assert response.status_code == 404
    assert "message" in response.data
    notification.refresh_from_db()
    assert notification.read_at is None


def test_read_all_marks_only_the_users_notifications(api_client):
    first = make_notification(7)
    second = make_notification(7)
    already_read = make_notification(7, read=True)
    other = make_notification(8)
    login(api_client, 7)

    response = api_client.post(reverse("notification-read-all"))

    assert response.status_code == 200
    assert response.data == {"updated": 2}
    for notification in (first, second, already_read):
        notification.refresh_from_db()
        assert notification.read_at is not None
    other.refresh_from_db()
    assert other.read_at is None

    again = api_client.post(reverse("notification-read-all"))
    assert again.status_code == 200
    assert again.data == {"updated": 0}


@pytest.mark.parametrize(
    "method,url_name,kwargs",
    [
        ("get", "notification-list", None),
        ("get", "notification-unread-count", None),
        ("post", "notification-read", {"notification_id": 1}),
        ("post", "notification-read-all", None),
    ],
)
def test_every_notification_endpoint_needs_a_token(api_client, method, url_name, kwargs):
    response = getattr(api_client, method)(reverse(url_name, kwargs=kwargs or {}))

    assert response.status_code == 401


def test_the_endpoints_are_in_the_schema(api_client):
    schema = api_client.get("/api/schema/?format=json").json()

    paths = schema["paths"]
    assert "get" in paths["/api/v1/notifications"]
    assert "get" in paths["/api/v1/notifications/unread-count"]
    assert "post" in paths["/api/v1/notifications/read-all"]
    assert "post" in paths["/api/v1/notifications/{notification_id}/read"]
    assert paths["/api/v1/notifications"]["get"]["responses"]["200"]["content"]["application/json"][
        "schema"
    ]
