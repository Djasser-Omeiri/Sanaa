from io import BytesIO

import pytest
from django.apps import apps
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.accounts import services as account_services
from apps.workers.models import Trade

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
    response = actor.http.post(
        reverse("auth-register"),
        {"full_name": name, "password": PASSWORD, "role": role, "phone": phone},
        format="json",
    )
    assert response.status_code == 201, response.data
    actor.sign_in(response.data["access"])
    actor.user_id = response.data["user"]["id"]
    actor.phone = phone
    return response


def make_staff(actor: Actor):
    user = account_services.register_user(
        full_name="Staff User", password=PASSWORD, role="worker", phone="0555000099"
    ).user
    user.roles.add(apps.get_model("accounts", "Role").objects.get(name="staff"))
    access, _ = account_services.issue_tokens(user=user)
    actor.sign_in(access)
    actor.user_id = user.id


def worker_with_approved_post(make_actor, staff, *, phone: str, name: str) -> Actor:
    """Register a worker, create the profile and one post, and let staff approve the post."""
    worker = make_actor()
    register(worker, role="worker", phone=phone, name=name)
    profile = worker.http.post(
        reverse("worker-profile"),
        {
            "bio": "I repair pipes.",
            "base_latitude": LATITUDE,
            "base_longitude": LONGITUDE,
            "search_radius_km": 15,
            "trade_ids": [Trade.objects.get(name="Plumber").id],
        },
        format="json",
    )
    assert profile.status_code == 201, profile.data
    worker.profile_id = profile.data["id"]
    post = worker.http.post(
        reverse("worker-posts"),
        {
            "title": "Bathroom pipes",
            "description": "Fixed a leaking pipe.",
            "photos": [image("1.png"), image("2.png"), image("3.png")],
        },
        format="multipart",
    )
    assert post.status_code == 201, post.data
    approved = staff.http.post(reverse("staff-post-approve", args=[post.data["id"]]))
    assert approved.status_code == 200, approved.data
    return worker


def create_request(client: Actor, staff: Actor, **over) -> int:
    """The client posts a request; it waits for the staff, who approve it (request moderation)."""
    data = {
        "trade_id": Trade.objects.get(name="Plumber").id,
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


def test_main_flow_from_request_to_review_and_score(make_actor):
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

    # The public page shows the score and the portfolio, and never a phone number.
    public = outsider.http.get(reverse("public-worker-profile", args=[worker.profile_id]))
    assert public.status_code == 200
    assert public.data["score"] == 5.0 and public.data["review_count"] == 1
    assert len(public.data["portfolio"]) == 1
    assert worker.phone not in str(public.data)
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

    public = client.http.get(reverse("public-worker-profile", args=[worker.profile_id]))
    assert public.data["review_count"] == 3
    assert public.data["score"] == 3.0

    # The next applicants list already shows the new score and count.
    request_id = create_request(client, staff)
    assert worker.http.post(reverse("request-apply", args=[request_id])).status_code == 201
    applicant = client.http.get(reverse("request-applicants", args=[request_id])).data["results"][0]
    assert applicant["score"] == 3.0 and applicant["review_count"] == 3


def test_pending_portfolio_is_hidden_until_staff_approves_it(make_actor):
    staff = make_actor()
    make_staff(staff)
    worker = make_actor()
    register(worker, role="worker", phone="0555000002", name="Karim Plumber")
    profile = worker.http.post(
        reverse("worker-profile"),
        {
            "bio": "Pipes.",
            "base_latitude": LATITUDE,
            "base_longitude": LONGITUDE,
            "search_radius_km": 15,
            "trade_ids": [Trade.objects.get(name="Plumber").id],
        },
        format="json",
    )
    post = worker.http.post(
        reverse("worker-posts"),
        {"title": "Pipes", "description": "Done.", "photos": [image(), image(), image()]},
        format="multipart",
    )
    public_posts = reverse("public-worker-posts", args=[profile.data["id"]])
    assert worker.http.get(public_posts).data == []

    reject = staff.http.post(
        reverse("staff-post-reject", args=[post.data["id"]]),
        {"rejection_reason": "Photos are too dark."},
        format="json",
    )
    assert reject.status_code == 200, reject.data
    own = worker.http.get(reverse("worker-posts")).data["results"][0]
    assert own["moderation_status"] == "rejected"
    assert own["rejection_reason"] == "Photos are too dark."
    assert worker.http.get(public_posts).data == []
