"""A3.2: phone numbers and exact locations stay private; photos carry no GPS data (FC2).

The demo data (seed_demo) gives six users and six requests. Every GET endpoint is called
as several users, and the JSON of each answer is searched for the values that must stay
hidden from that user.
"""

import json
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db

PASSWORD = "Demo-Pass-2026"
STAFF, AMINE, LYDIA = "0555100000", "0555100001", "0555100002"
KARIM, YACINE, SAMIR = "0555100011", "0555100012", "0555100013"
CLIENT_PHONES = {AMINE, LYDIA}
WORKER_PHONES = {KARIM, YACINE, SAMIR}
ALL_PHONES = CLIENT_PHONES | WORKER_PHONES | {STAFF}
# Exact positions used by the demo: the requests and the workers' base positions.
EXACT_POSITIONS = ["36.7538", "3.0589", "36.7450", "3.0700", "36.7600", "3.0500"]
GET_URLS = (
    ["/api/v1/me", "/api/v1/trades", "/api/v1/workers/me/profile", "/api/v1/workers/me/posts"]
    + ["/api/v1/requests/mine", "/api/v1/requests/nearby", "/api/v1/applications/mine"]
    + ["/api/v1/workers?trade=1&lat=36.75&lng=3.05&radius_km=50"]
    + [f"/api/v1/requests/{n}" for n in range(1, 8)]
    + [f"/api/v1/requests/{n}/applications" for n in range(1, 8)]
    + [f"/api/v1/workers/{n}" for n in range(1, 4)]
    + [f"/api/v1/workers/{n}/posts" for n in range(1, 4)]
    + [f"/api/v1/workers/{n}/reviews" for n in range(1, 4)]
    + [f"/api/v1/staff/requests?status={s}" for s in ("pending", "approved", "rejected")]
)


@pytest.fixture(autouse=True)
def demo(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    call_command("seed_demo")


def login(phone: str) -> APIClient:
    client = APIClient()
    response = client.post(
        reverse("auth-login"), {"identifier": phone, "password": PASSWORD}, format="json"
    )
    assert response.status_code == 200, response.data
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
    return client


def answers(phone: str) -> dict[str, str]:
    """The JSON text of every GET endpoint that answers 200 for this user."""
    client = login(phone)
    found = {}
    for url in GET_URLS:
        response = client.get(url)
        if response.status_code == 200:
            found[url] = json.dumps(response.json())
    assert found, "no endpoint answered"
    return found


def test_anonymous_users_can_only_register_and_log_in():
    client = APIClient()
    for url in GET_URLS:
        assert client.get(url).status_code == 401, url


def test_a_worker_never_sees_a_client_phone_or_an_exact_request_position():
    for phone in WORKER_PHONES:
        for url, text in answers(phone).items():
            for hidden in CLIENT_PHONES:
                assert hidden not in text, f"{phone} sees the client phone {hidden} in {url}"
            if url.startswith("/api/v1/requests/") or url.endswith("nearby"):
                for position in ("36.7538", "3.0589"):
                    assert position not in text, f"{phone} sees an exact position in {url}"


def test_a_client_never_sees_a_worker_phone_outside_their_own_requests():
    # Lydia has no request that Yacine applied to or was confirmed for.
    for url, text in answers(LYDIA).items():
        assert "0555100012" not in text, f"Lydia sees Yacine's phone in {url}"
    # Public pages never show any phone to a client.
    for url, text in answers(AMINE).items():
        if url.startswith("/api/v1/workers") and "/me/" not in url:
            for phone in ALL_PHONES:
                assert phone not in text, f"a phone appears in the public page {url}"


def test_the_staff_screens_show_no_phone_and_no_position():
    found = answers(STAFF)
    assert "/api/v1/staff/requests?status=pending" in found  # the request moderation queue
    for url, text in found.items():
        if url == "/api/v1/me":
            continue
        for phone in ALL_PHONES - {STAFF}:
            assert phone not in text, f"staff sees {phone} in {url}"
        if url.startswith("/api/v1/staff/"):
            for position in EXACT_POSITIONS:
                assert position not in text, f"staff sees an exact position in {url}"


def test_a_worker_who_is_not_involved_cannot_read_a_request():
    yacine = login(YACINE)  # an electrician: the plumbing requests are not his, and request 7
    # (an electrical job) still waits for the staff: request moderation hides it from him too
    for number in range(1, 8):
        assert yacine.get(f"/api/v1/requests/{number}").status_code in (403, 404)
        assert yacine.get(f"/api/v1/requests/{number}/applications").status_code == 403


def test_only_the_owner_sees_the_exact_position_and_the_applicant_phones():
    amine = login(AMINE)
    mine = amine.get("/api/v1/requests/mine").data["results"][0]
    detail = json.dumps(amine.get(f"/api/v1/requests/{mine['id']}").json())
    assert "36.7538" in detail  # the owner gets his own position back
    lydia = login(LYDIA)
    assert lydia.get(f"/api/v1/requests/{mine['id']}").status_code in (403, 404)
    assert lydia.get(f"/api/v1/requests/{mine['id']}/applications").status_code == 403


def jpeg_with_gps(name: str) -> SimpleUploadedFile:
    """A photo like the ones a phone takes: it carries the GPS position of the place."""
    exif = Image.Exif()
    exif[0x010F] = "Phone maker"
    gps = exif.get_ifd(0x8825)
    gps[1], gps[2], gps[3], gps[4] = "N", (36.0, 45.0, 13.7), "E", (3.0, 3.0, 32.0)
    buffer = BytesIO()
    Image.new("RGB", (40, 30), "navy").save(buffer, format="JPEG", exif=exif)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/jpeg")


def stored_exif(url: str):
    """The EXIF data of a photo, read through its link (there is no /media/ route)."""
    served = APIClient().get(url)
    assert served.status_code == 200
    with Image.open(BytesIO(b"".join(served.streaming_content))) as stored:
        return dict(stored.getexif()), dict(stored.getexif().get_ifd(0x8825)), stored.size


def test_uploaded_photos_lose_their_gps_data():
    amine = login(AMINE)
    created = amine.post(
        reverse("request-create"),
        {
            "trade_id": 1,
            "description": "A photo with a position inside.",
            "latitude": "36.753800",
            "longitude": "3.058900",
            "general_area": "Bab Ezzouar",
            "photos": [jpeg_with_gps("home.jpg")],
        },
        format="multipart",
    )
    assert created.status_code == 201, created.data
    photo_url = amine.get(f"/api/v1/requests/{created.data['id']}").data["photos"][0]["image"]
    exif, gps, size = stored_exif(photo_url)
    assert gps == {} and exif == {}, "the stored request photo still has EXIF data"
    assert size == (40, 30)

    karim = login(KARIM)
    post = karim.post(
        reverse("worker-posts"),
        {
            "title": "With position",
            "description": "Work photos.",
            "photos": [jpeg_with_gps(f"{n}.jpg") for n in range(3)],
        },
        format="multipart",
    )
    assert post.status_code == 201, post.data
    for photo in post.data["photos"]:
        exif, gps, _ = stored_exif(photo["image"])
        assert gps == {} and exif == {}, "a stored portfolio photo still has EXIF data"


@pytest.mark.parametrize("image_format", ["PNG", "WEBP", "JPEG"])
def test_stripping_keeps_the_picture_in_every_accepted_format(image_format):
    from sanaa_common.images import strip_metadata

    buffer = BytesIO()
    Image.new("RGB", (20, 10), (200, 30, 30)).save(buffer, format=image_format)
    upload = SimpleUploadedFile("a.img", buffer.getvalue())
    with Image.open(strip_metadata(upload)) as clean:
        assert clean.format == image_format and clean.size == (20, 10)
        assert clean.convert("RGB").getpixel((0, 0))[0] > 150  # still red


def test_stripping_keeps_palette_images():
    from sanaa_common.images import strip_metadata

    buffer = BytesIO()
    Image.new("P", (8, 8)).save(buffer, format="PNG")
    with Image.open(strip_metadata(SimpleUploadedFile("p.png", buffer.getvalue()))) as clean:
        assert clean.size == (8, 8)


def damaged_jpeg_with_gps(cut: int) -> bytes:
    """A phone photo with a GPS position, cut short like an interrupted upload."""
    exif = Image.Exif()
    gps = exif.get_ifd(0x8825)
    gps[1], gps[2], gps[3], gps[4] = "N", (36.0, 45.0, 13.7), "E", (3.0, 3.0, 32.0)
    buffer = BytesIO()
    Image.new("RGB", (400, 300), "navy").save(buffer, format="JPEG", exif=exif)
    return buffer.getvalue()[:-cut]


@pytest.mark.parametrize("cut", [1, 200])
def test_a_photo_that_cannot_be_re_encoded_is_rejected_never_stored_as_it_is(cut):
    from sanaa_common.exceptions import ApplicationError
    from sanaa_common.images import strip_metadata

    upload = SimpleUploadedFile("t.jpg", damaged_jpeg_with_gps(cut), content_type="image/jpeg")
    with pytest.raises(ApplicationError):
        strip_metadata(upload)


def test_a_file_that_is_not_a_supported_image_is_rejected():
    from sanaa_common.exceptions import ApplicationError
    from sanaa_common.images import strip_metadata

    with pytest.raises(ApplicationError):
        strip_metadata(SimpleUploadedFile("notes.txt", b"not an image"))


def test_the_api_answers_400_for_a_damaged_photo_and_stores_nothing(settings):
    from apps.jobs.models import JobRequest

    before = JobRequest.objects.count()
    response = login(AMINE).post(
        reverse("request-create"),
        {
            "trade_id": 1,
            "description": "A damaged photo.",
            "latitude": "36.753800",
            "longitude": "3.058900",
            "general_area": "Bab Ezzouar",
            "photos": [
                jpeg_with_gps("good.jpg"),
                SimpleUploadedFile("bad.jpg", damaged_jpeg_with_gps(1), content_type="image/jpeg"),
            ],
        },
        format="multipart",
    )
    assert response.status_code == 400, response.content
    assert JobRequest.objects.count() == before  # no request without its photos
    assert not list(settings.MEDIA_ROOT.rglob("*.jpg"))  # no file left on the disk
