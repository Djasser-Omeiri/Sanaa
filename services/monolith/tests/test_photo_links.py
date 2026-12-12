"""A3.2: uploaded photos are reached only through signed links (FC2).

There is no /media/ route. The API gives a link to a user who may see the photo, and the
photo view serves the file only for a valid, unexpired link of the right kind.
"""

import re
from decimal import Decimal
from io import BytesIO

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from apps.jobs import services as job_services
from apps.jobs.tests.factories import approve
from apps.workers import selectors as worker_selectors
from apps.workers import services as worker_services

pytestmark = pytest.mark.django_db

PASSWORD = "Demo-Pass-2026"
AMINE, KARIM, YACINE = "0555100001", "0555100011", "0555100012"
LINK = re.compile(r"/api/v1/photos/(post|request)/[^\"]+")


@pytest.fixture(autouse=True)
def demo(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    call_command("seed_demo")


def image() -> SimpleUploadedFile:
    buffer = BytesIO()
    Image.new("RGB", (8, 8), "blue").save(buffer, format="PNG")
    return SimpleUploadedFile("p.png", buffer.getvalue(), content_type="image/png")


def user_id(phone: str) -> int:
    return get_user_model().objects.get(phone=phone).id


def login(phone: str) -> APIClient:
    client = APIClient()
    response = client.post(
        reverse("auth-login"), {"identifier": phone, "password": PASSWORD}, format="json"
    )
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
    return client


@pytest.fixture
def request_with_photo():
    trade_id = next(t.id for t in worker_selectors.list_trades() if t.name == "Plumber")
    job_request = job_services.create_request(
        client_user_id=user_id(AMINE),
        trade_id=trade_id,
        description="Leaking pipe.",
        latitude=Decimal("36.7538"),
        longitude=Decimal("3.0589"),
        general_area="Bab Ezzouar",
        photos=[image()],
    )
    return approve(job_request)  # request moderation: workers only see approved requests


def request_photo_link(job_request) -> str:
    response = login(AMINE).get(f"/api/v1/requests/{job_request.id}")
    assert response.status_code == 200
    return response.json()["photos"][0]["image"]


def test_the_owner_gets_a_link_and_the_file_comes_without_a_login(request_with_photo):
    link = request_photo_link(request_with_photo)
    assert link.startswith("/api/v1/photos/request/")
    response = APIClient().get(link)  # an <img> tag sends no JWT
    assert response.status_code == 200
    assert response["Content-Type"] == "image/png"
    assert b"".join(response.streaming_content).startswith(b"\x89PNG")


def test_a_worker_of_the_trade_gets_a_link_only_while_the_request_is_open(request_with_photo):
    karim = login(KARIM)
    open_view = karim.get(f"/api/v1/requests/{request_with_photo.id}").json()
    assert LINK.search(str(open_view["photos"]))

    job_services.apply_to_request(request_id=request_with_photo.id, worker_user_id=user_id(KARIM))
    application = login(AMINE).get(f"/api/v1/requests/{request_with_photo.id}/applications")
    application_id = application.json()["results"][0]["application_id"]
    job_services.confirm_worker(
        request_id=request_with_photo.id,
        application_id=application_id,
        client_user_id=user_id(AMINE),
    )
    closed_view = karim.get(f"/api/v1/requests/{request_with_photo.id}")
    assert not LINK.search(closed_view.content.decode())


def test_a_worker_of_another_trade_gets_no_link(request_with_photo):
    response = login(YACINE).get(f"/api/v1/requests/{request_with_photo.id}")
    assert response.status_code in (403, 404)
    assert not LINK.search(response.content.decode())


def test_a_pending_post_photo_is_shown_to_its_owner_but_not_to_the_public():
    karim_id = user_id(KARIM)
    worker_services.create_post(
        user_id=karim_id,
        title="Pending",
        description="Not reviewed.",
        photos=[image() for _ in range(3)],
    )
    profile = worker_selectors.get_profile(user_id=karim_id)

    mine = login(KARIM).get("/api/v1/workers/me/posts").content.decode()
    public = login(AMINE).get(f"/api/v1/workers/{profile.id}/posts").content.decode()
    # Karim sees his two posts (3 photos each); the public sees only the approved one.
    assert len(LINK.findall(mine)) == 6
    assert len(LINK.findall(public)) == 3
    assert "Pending" not in public


def test_a_link_of_the_wrong_kind_a_forged_link_and_a_cut_link_give_404(request_with_photo):
    link = request_photo_link(request_with_photo)
    token = link.rsplit("/", 1)[1]
    client = APIClient()
    assert client.get(f"/api/v1/photos/post/{token}").status_code == 404  # request token
    assert client.get("/api/v1/photos/request/not-a-token").status_code == 404
    assert client.get(f"/api/v1/photos/request/{token[:-3]}xyz").status_code == 404
    assert client.get(link).status_code == 200


def test_a_link_expires(request_with_photo, monkeypatch):
    link = request_photo_link(request_with_photo)
    monkeypatch.setattr("sanaa_common.photo_urls.PHOTO_LINK_MAX_AGE", -1)
    assert APIClient().get(link).status_code == 404


def test_the_media_folder_is_not_served(request_with_photo):
    stored = request_with_photo.photos.get().image
    assert APIClient().get("/media/" + stored.name).status_code == 404
    assert APIClient().get("/" + stored.url.lstrip("/")).status_code == 404
