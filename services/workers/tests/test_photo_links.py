"""M3.2 (A3.2): the portfolio photos are files of this service, reached only through signed
links /api/v1/photos/post/{token}. A forged, changed, cut or expired link gives 404, and the
media folder itself is never served.
"""

import re
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from apps.workers.models import PostPhoto
from tests.helpers import actor, image, make_post, make_profile, staff_actor

pytestmark = pytest.mark.django_db
LINK = re.compile(r"/api/v1/photos/post/[^\"']+")


@pytest.fixture
def worker_with_two_posts():
    """Karim: one approved post and one pending post, 3 photos each."""
    staff = staff_actor()
    karim = actor("worker", "0555000002", "Karim Plumber")
    profile = make_profile(karim)
    approved = make_post(karim, title="Approved")
    assert staff.post(f"/api/v1/staff/posts/{approved['id']}/approve").status_code == 200
    make_post(karim, title="Pending")
    return karim, profile


def first_link(worker) -> str:
    return worker.get("/api/v1/workers/me/posts").data["results"][0]["photos"][0]["image"]


def test_a_link_opens_the_file_without_a_login(worker_with_two_posts):
    karim, _ = worker_with_two_posts
    link = first_link(karim)
    assert link.startswith("/api/v1/photos/post/")
    response = APIClient().get(link)  # an <img> tag sends no JWT
    assert response.status_code == 200
    assert response["Content-Type"] == "image/png"
    assert b"".join(response.streaming_content).startswith(b"\x89PNG")


def test_a_pending_post_photo_is_shown_to_its_owner_but_not_to_the_public(
    worker_with_two_posts,
):
    karim, profile = worker_with_two_posts
    client = actor("client", "0555000001", "Amine Client")
    mine = karim.get("/api/v1/workers/me/posts").content.decode()
    public = client.get(f"/api/v1/workers/{profile['id']}/posts").content.decode()
    # Karim sees his two posts (3 photos each); the public sees only the approved one.
    assert len(LINK.findall(mine)) == 6
    assert len(LINK.findall(public)) == 3
    assert "Pending" not in public


def test_a_forged_a_cut_and_a_wrong_kind_link_give_404(worker_with_two_posts):
    karim, _ = worker_with_two_posts
    link = first_link(karim)
    token = link.rsplit("/", 1)[1]
    anonymous = APIClient()
    assert anonymous.get("/api/v1/photos/post/not-a-token").status_code == 404
    assert anonymous.get(f"/api/v1/photos/post/{token[:-3]}xyz").status_code == 404
    assert anonymous.get(f"/api/v1/photos/request/{token}").status_code == 404  # not here
    assert anonymous.get(link).status_code == 200


def test_a_link_expires(worker_with_two_posts, monkeypatch):
    karim, _ = worker_with_two_posts
    link = first_link(karim)
    monkeypatch.setattr("sanaa_common.photo_urls.PHOTO_LINK_MAX_AGE", -1)
    assert APIClient().get(link).status_code == 404


def test_the_media_folder_is_not_served(worker_with_two_posts):
    stored = PostPhoto.objects.first().image
    assert APIClient().get("/media/" + stored.name).status_code == 404
    assert APIClient().get("/" + stored.url.lstrip("/")).status_code == 404


def jpeg_with_gps(name: str) -> SimpleUploadedFile:
    """A photo like the ones a phone takes: it carries the GPS position of the place."""
    exif = Image.Exif()
    exif[0x010F] = "Phone maker"
    gps = exif.get_ifd(0x8825)
    gps[1], gps[2], gps[3], gps[4] = "N", (36.0, 45.0, 13.7), "E", (3.0, 3.0, 32.0)
    buffer = BytesIO()
    Image.new("RGB", (40, 30), "navy").save(buffer, format="JPEG", exif=exif)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/jpeg")


def test_uploaded_portfolio_photos_lose_their_gps_data():
    karim = actor("worker", "0555000002", "Karim Plumber")
    make_profile(karim)
    post = make_post(karim, photos=[jpeg_with_gps(f"{n}.jpg") for n in range(3)])
    for photo in post["photos"]:
        served = APIClient().get(photo["image"])
        assert served.status_code == 200
        with Image.open(BytesIO(b"".join(served.streaming_content))) as stored:
            assert dict(stored.getexif()) == {}, "a stored portfolio photo still has EXIF data"
            assert stored.size == (40, 30)


def test_png_upload_still_works():
    karim = actor("worker", "0555000002", "Karim Plumber")
    make_profile(karim)
    post = make_post(karim, photos=[image(f"{n}.png", "red") for n in range(3)])
    assert len(post["photos"]) == 3
