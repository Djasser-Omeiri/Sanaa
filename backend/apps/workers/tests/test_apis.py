from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.accounts import services as account_services
from apps.workers.models import PortfolioPost, Trade

PASSWORD = "Str0ng-Pass-2026"

pytestmark = pytest.mark.django_db


@pytest.fixture
def media_root(tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


def make_photos(count: int = 3):
    image = BytesIO()
    Image.new("RGB", (1, 1), "white").save(image, format="PNG")
    content = image.getvalue()
    return [
        SimpleUploadedFile(f"photo-{index}.png", content, content_type="image/png")
        for index in range(count)
    ]


def authenticate(api_client, *, role: str = "worker", phone: str = "0555000001"):
    result = account_services.register_user(
        full_name=f"{role.title()} User", password=PASSWORD, role=role, phone=phone
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {result.access}")
    return result.user


def profile_payload(**over):
    data = {
        "bio": "I repair pipes.",
        "base_latitude": "36.753800",
        "base_longitude": "3.058900",
        "search_radius_km": 15,
        "trade_ids": [Trade.objects.get(name="Plumber").id],
    }
    data.update(over)
    return data


def create_profile(api_client):
    assert (
        api_client.post(reverse("worker-profile"), profile_payload(), format="json").status_code
        == 201
    )


def test_trades_requires_authentication(api_client):
    assert api_client.get(reverse("trades")).status_code == 401


def test_authenticated_user_can_list_trades(api_client):
    authenticate(api_client)
    response = api_client.get(reverse("trades"))
    assert response.status_code == 200
    assert {trade["name"] for trade in response.data} >= {"Plumber", "Electrician"}


def test_worker_can_create_read_and_update_profile(api_client):
    user = authenticate(api_client)
    url = reverse("worker-profile")

    created = api_client.post(url, profile_payload(), format="json")
    assert created.status_code == 201
    assert created.data["user_id"] == user.id
    assert created.data["search_radius_km"] == 15
    assert [trade["name"] for trade in created.data["trades"]] == ["Plumber"]

    fetched = api_client.get(url)
    assert fetched.status_code == 200
    assert fetched.data["bio"] == "I repair pipes."

    carpenter = Trade.objects.get(name="Carpenter")
    updated = api_client.patch(
        url,
        {"bio": "I build cabinets.", "trade_ids": [carpenter.id], "search_radius_km": 25},
        format="json",
    )
    assert updated.status_code == 200
    assert updated.data["bio"] == "I build cabinets."
    assert updated.data["search_radius_km"] == 25
    assert [trade["name"] for trade in updated.data["trades"]] == ["Carpenter"]


def test_client_cannot_create_profile(api_client):
    authenticate(api_client, role="client")
    response = api_client.post(reverse("worker-profile"), profile_payload(), format="json")
    assert response.status_code == 403


def test_duplicate_profile_is_409(api_client):
    authenticate(api_client)
    url = reverse("worker-profile")
    assert api_client.post(url, profile_payload(), format="json").status_code == 201
    assert api_client.post(url, profile_payload(), format="json").status_code == 409


def test_unknown_trade_is_404_and_bad_input_is_400(api_client):
    authenticate(api_client)
    url = reverse("worker-profile")
    assert (
        api_client.post(url, profile_payload(trade_ids=[999999]), format="json").status_code == 404
    )
    assert api_client.post(url, profile_payload(trade_ids=[]), format="json").status_code == 400
    assert (
        api_client.post(url, profile_payload(base_latitude="120.000000"), format="json").status_code
        == 400
    )


def test_worker_without_profile_gets_404(api_client):
    authenticate(api_client)
    assert api_client.get(reverse("worker-profile")).status_code == 404


def test_worker_can_create_read_and_update_posts(api_client, media_root):
    authenticate(api_client)
    create_profile(api_client)
    url = reverse("worker-posts")

    created = api_client.post(
        url,
        {
            "title": "Bathroom pipes",
            "description": "Fixed a leaking pipe.",
            "photos": make_photos(),
        },
        format="multipart",
    )
    assert created.status_code == 201
    assert created.data["moderation_status"] == "pending"
    assert len(created.data["photos"]) == 3

    listed = api_client.get(url)
    assert listed.status_code == 200
    assert listed.data["count"] == 1
    assert len(listed.data["results"]) == 1
    assert listed.data["results"][0]["title"] == "Bathroom pipes"

    PortfolioPost.objects.filter(id=created.data["id"]).update(moderation_status="approved")
    updated = api_client.patch(
        url,
        {"post_id": created.data["id"], "title": "Edited title", "photos": make_photos(4)},
        format="multipart",
    )
    assert updated.status_code == 200
    assert updated.data["title"] == "Edited title"
    assert updated.data["moderation_status"] == "pending"
    assert len(updated.data["photos"]) == 4


def test_client_cannot_create_post(api_client, media_root):
    authenticate(api_client, role="client")
    response = api_client.post(
        reverse("worker-posts"),
        {"title": "Not allowed", "description": "Client cannot post.", "photos": make_photos()},
        format="multipart",
    )
    assert response.status_code == 403


def test_post_create_rejects_bad_photos(api_client, media_root):
    authenticate(api_client)
    create_profile(api_client)
    url = reverse("worker-posts")

    too_few = api_client.post(
        url,
        {"title": "Too few", "description": "Only two photos.", "photos": make_photos(2)},
        format="multipart",
    )
    assert too_few.status_code == 400

    not_images = [
        SimpleUploadedFile(f"not-image-{index}.png", b"not an image", content_type="image/png")
        for index in range(3)
    ]
    bad_image = api_client.post(
        url,
        {"title": "Bad image", "description": "Not an image.", "photos": not_images},
        format="multipart",
    )
    assert bad_image.status_code == 400


def test_worker_cannot_update_another_workers_post(api_client, media_root):
    authenticate(api_client, phone="0555000001")
    create_profile(api_client)
    created = api_client.post(
        reverse("worker-posts"),
        {"title": "Owner post", "description": "Owned by first worker.", "photos": make_photos()},
        format="multipart",
    )
    assert created.status_code == 201

    authenticate(api_client, phone="0555000002")
    create_profile(api_client)
    updated = api_client.patch(
        reverse("worker-posts"),
        {"post_id": created.data["id"], "title": "Stolen"},
        format="multipart",
    )
    assert updated.status_code == 404


def test_update_missing_post_is_404(api_client, media_root):
    authenticate(api_client)
    create_profile(api_client)

    updated = api_client.patch(
        reverse("worker-posts"),
        {"post_id": 999999, "title": "Missing"},
        format="multipart",
    )
    assert updated.status_code == 404


def test_post_list_is_paginated(api_client, media_root):
    authenticate(api_client)
    create_profile(api_client)
    url = reverse("worker-posts")
    for index in range(3):
        created = api_client.post(
            url,
            {
                "title": f"Post {index}",
                "description": "Paginated post.",
                "photos": make_photos(),
            },
            format="multipart",
        )
        assert created.status_code == 201

    page = api_client.get(url, {"limit": 2})
    assert page.status_code == 200
    assert page.data["count"] == 3
    assert len(page.data["results"]) == 2
    assert page.data["next"] is not None
