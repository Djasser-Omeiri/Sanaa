from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from tests import fake_auth, fake_workers

PASSWORD = "Str0ng-Pass-2026"
LATITUDE, LONGITUDE = "36.753800", "3.058900"

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def media_in_tmp(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


def image(name: str = "photo.png") -> SimpleUploadedFile:
    buffer = BytesIO()
    Image.new("RGB", (10, 10), "white").save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


class Actor:
    """One person with their own API client and token."""

    def __init__(self, api_client_factory):
        self.http = api_client_factory()
        self.user_id = None

    def sign_in(self, access: str):
        self.http.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")


@pytest.fixture
def make_actor():
    from rest_framework.test import APIClient

    def build():
        return Actor(APIClient)

    return build


def register(actor: Actor, *, role: str, phone: str, name: str):
    """Registration happens in the auth service since M3.1: here a token from the fake auth
    (make_token) stands in for it, and the rest of the story goes through this API. The whole
    story across the real services is scripts/smoke.py (M7.2)."""
    result = fake_auth.register_user(full_name=name, password=PASSWORD, role=role, phone=phone)
    actor.sign_in(result.access)
    actor.user_id = result.user.id
    actor.phone = phone
    return result


def make_staff(actor: Actor):
    user = fake_auth.register_user(
        full_name="Staff User", password=PASSWORD, role="worker", phone="0555000099"
    ).user
    fake_auth.add_role(user, "staff")
    access, _ = fake_auth.issue_tokens(user=user)
    actor.sign_in(access)
    actor.user_id = user.id


def worker_with_approved_post(make_actor, staff, *, phone: str, name: str) -> Actor:
    """A worker with a profile and one approved post.

    Profiles and posts live in the workers service since M3.2: the fake workers service holds
    them here, and the workers service tests the real endpoints (its tests/test_story.py).
    """
    worker = make_actor()
    register(worker, role="worker", phone=phone, name=name)
    profile = fake_workers.create_profile(
        user_id=worker.user_id,
        bio="I repair pipes.",
        base_latitude=LATITUDE,
        base_longitude=LONGITUDE,
        search_radius_km=15,
        trade_ids=[fake_workers.trade_id("Plumber")],
    )
    worker.profile_id = profile.id
    post = fake_workers.create_post(
        user_id=worker.user_id, title="Bathroom pipes", description="Fixed a leaking pipe."
    )
    fake_workers.approve_post(post_id=post.id, staff_user_id=staff.user_id)
    return worker


def create_request(client: Actor, staff: Actor, **over) -> int:
    """The client posts a request; it waits for the staff, who approve it (request moderation)."""
    data = {
        "trade_id": fake_workers.trade_id("Plumber"),
        "description": "The kitchen tap is leaking.",
        "latitude": LATITUDE,
        "longitude": LONGITUDE,
        "general_area": "Bab Ezzouar",
        "photos": [image()],
    }
    data.update(over)
    response = client.http.post(reverse("request-create"), data, format="multipart")
    assert response.status_code == 201, response.data
    assert response.data["status"] == "open"
    assert response.data["moderation_status"] == "pending"
    request_id = response.data["id"]
    approved = staff.http.post(reverse("staff-request-approve", args=[request_id]))
    assert approved.status_code == 200, approved.data
    assert approved.data["moderation_status"] == "approved"
    return request_id


def confirm_and_complete(client: Actor, worker: Actor, request_id: int):
    apply = worker.http.post(reverse("request-apply", args=[request_id]))
    assert apply.status_code == 201, apply.data
    applicants = client.http.get(reverse("request-applicants", args=[request_id]))
    application_id = applicants.data["results"][0]["application_id"]
    confirmed = client.http.post(reverse("request-confirm", args=[request_id, application_id]))
    assert confirmed.status_code == 200, confirmed.data
    done = client.http.post(reverse("request-complete", args=[request_id]))
    assert done.status_code == 200, done.data
    assert done.data["status"] == "completed"


def test_main_flow_from_request_to_review_and_score(make_actor, fake_services):
    staff = make_actor()
    make_staff(staff)
    client = make_actor()
    register(client, role="client", phone="0555000001", name="Amine Client")
    worker = worker_with_approved_post(make_actor, staff, phone="0555000002", name="Karim Plumber")
    outsider = make_actor()
    register(outsider, role="worker", phone="0555000003", name="Other Worker")

    request_id = create_request(client, staff)

    # The worker finds the request nearby, applies once, and cannot apply twice.
    nearby = worker.http.get(reverse("request-nearby"))
    assert nearby.status_code == 200
    assert [item["id"] for item in nearby.data["results"]] == [request_id]
    assert worker.http.post(reverse("request-apply", args=[request_id])).status_code == 201
    assert worker.http.post(reverse("request-apply", args=[request_id])).status_code == 409
    mine = worker.http.get(reverse("application-mine"))
    assert mine.data["count"] == 1

    # The client sees the applicant with portfolio, phone and a score that is still empty.
    applicants = client.http.get(reverse("request-applicants", args=[request_id]))
    assert applicants.status_code == 200
    applicant = applicants.data["results"][0]
    assert applicant["worker_user_id"] == worker.user_id
    assert applicant["phone"] == worker.phone
    assert len(applicant["portfolio"]) == 1
    assert applicant["score"] is None and applicant["review_count"] == 0

    # Nobody else can see the applicants, confirm, complete or review too early.
    application_id = applicant["application_id"]
    assert worker.http.get(reverse("request-applicants", args=[request_id])).status_code == 403
    confirm_url = reverse("request-confirm", args=[request_id, application_id])
    assert worker.http.post(confirm_url).status_code == 403
    review_url = reverse("request-review", args=[request_id])
    assert client.http.post(review_url, {"rating": 5}, format="json").status_code == 409

    # The client confirms, then marks the job completed; only the client can do it.
    assert client.http.post(confirm_url).status_code == 200
    complete_url = reverse("request-complete", args=[request_id])
    assert worker.http.post(complete_url).status_code == 403
    assert client.http.post(complete_url).status_code == 200
    detail = client.http.get(reverse("request-detail", args=[request_id]))
    assert detail.data["status"] == "completed"
    assert detail.data["confirmed_worker"]["phone"] == worker.phone

    # Only the client who owns the request can review, once, after completion.
    assert outsider.http.post(review_url, {"rating": 5}, format="json").status_code == 403
    assert client.http.post(review_url, {"rating": 6}, format="json").status_code == 400
    # Before the review: 404 for the owner (so the app shows the form), 403 for anyone else.
    assert client.http.get(review_url).status_code == 404
    assert outsider.http.get(review_url).status_code == 403
    created = client.http.post(
        review_url, {"rating": 5, "comment": "Fast and clean."}, format="json"
    )
    assert created.status_code == 201, created.data
    assert client.http.post(review_url, {"rating": 4}, format="json").status_code == 409
    # After: the owner can read it back, from any device.
    mine = client.http.get(review_url)
    assert mine.status_code == 200 and mine.data["rating"] == 5
    assert outsider.http.get(review_url).status_code == 403

    # The review updated the score in the workers service (temporary internal call, M3.2;
    # the review.created event replaces it in M4.6). The public page is tested there.
    score_update = ("POST", "workers", f"/internal/workers/{worker.user_id}/score-update")
    assert fake_services.calls.count(score_update) == 1
    profile = fake_workers.get_profile(user_id=worker.user_id)
    assert profile.score == 5.0 and profile.review_count == 1
    # The public list of reviews stays here, with the reviews, and shows no phone number.
    reviews = outsider.http.get(reverse("worker-reviews", args=[worker.profile_id]))
    assert reviews.data["count"] == 1
    assert reviews.data["results"][0]["rating"] == 5
    assert worker.phone not in str(reviews.data)


def test_score_is_the_average_weighted_by_the_number_of_reviews(make_actor):
    staff = make_actor()
    make_staff(staff)
    client = make_actor()
    register(client, role="client", phone="0555000001", name="Amine Client")
    worker = worker_with_approved_post(make_actor, staff, phone="0555000002", name="Karim Plumber")

    for rating in (5, 3, 1):
        request_id = create_request(client, staff)
        confirm_and_complete(client, worker, request_id)
        review = client.http.post(
            reverse("request-review", args=[request_id]), {"rating": rating}, format="json"
        )
        assert review.status_code == 201, review.data

    profile = fake_workers.get_profile(user_id=worker.user_id)
    assert profile.review_count == 3
    assert profile.score == 3.0

    # The next applicants list already shows the new score and count.
    request_id = create_request(client, staff)
    assert worker.http.post(reverse("request-apply", args=[request_id])).status_code == 201
    applicant = client.http.get(reverse("request-applicants", args=[request_id])).data["results"][0]
    assert applicant["score"] == 3.0 and applicant["review_count"] == 3


# The portfolio moderation (pending posts hidden until staff approve them) moved to the
# workers service with the posts in M3.2: services/workers/tests/test_story.py.
