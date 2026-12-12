"""Small helpers for the story tests of the workers service (M3.2)."""

from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from apps.workers.models import Trade
from tests import fake_auth

LATITUDE, LONGITUDE = "36.753800", "3.058900"


def image(name: str = "photo.png", color: str = "white") -> SimpleUploadedFile:
    buffer = BytesIO()
    Image.new("RGB", (10, 10), color).save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


def actor(role: str, phone: str, name: str) -> APIClient:
    """An API client signed in as a new user of the fake auth (.user_id, .phone set)."""
    result = fake_auth.register_user(full_name=name, role=role, phone=phone)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {result.access}")
    client.user_id, client.phone = result.user.id, phone
    return client


def staff_actor() -> APIClient:
    user = fake_auth.register_user(full_name="Staff User", role="worker", phone="0555000099").user
    fake_auth.add_role(user, "staff")
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {fake_auth.token(user)}")
    client.user_id = user.id
    return client


def plumber_id() -> int:
    return Trade.objects.get(name="Plumber").id


def make_profile(worker: APIClient, **over) -> dict:
    data = {
        "bio": "I repair pipes.",
        "base_latitude": LATITUDE,
        "base_longitude": LONGITUDE,
        "search_radius_km": 15,
        "trade_ids": [plumber_id()],
    }
    data.update(over)
    response = worker.post("/api/v1/workers/me/profile", data, format="json")
    assert response.status_code == 201, response.data
    return response.data


def make_post(worker: APIClient, title: str = "Bathroom pipes", photos=None) -> dict:
    response = worker.post(
        "/api/v1/workers/me/posts",
        {
            "title": title,
            "description": "Fixed a leaking pipe.",
            "photos": photos or [image("1.png"), image("2.png"), image("3.png")],
        },
        format="multipart",
    )
    assert response.status_code == 201, response.data
    return response.data
