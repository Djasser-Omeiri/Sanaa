import pytest
from django.core.management import call_command
from django.urls import reverse
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def media_in_tmp(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


def login(phone: str) -> APIClient:
    client = APIClient()
    response = client.post(
        reverse("auth-login"),
        {"identifier": phone, "password": "Demo-Pass-2026"},
        format="json",
    )
    assert response.status_code == 200, response.data
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {response.data['access']}")
    return client


def test_seed_demo_builds_the_demo_and_is_safe_to_run_twice():
    call_command("seed_demo")
    call_command("seed_demo")  # the second run changes nothing

    amine = login("0555100001")
    requests = amine.get(reverse("request-mine")).data["results"]
    assert sorted((item["status"], item["moderation_status"]) for item in requests) == [
        ("completed", "approved"),
        ("open", "approved"),
        ("open", "pending"),  # request moderation: one request waits for the staff
        ("worker_confirmed", "approved"),
    ]
    staff = login("0555100000")
    queue = staff.get(reverse("staff-requests")).data
    assert [item["description"] for item in queue] == ["A socket sparks in the living room."]

    lydia = login("0555100002")
    open_request = next(
        item
        for item in lydia.get(reverse("request-mine")).data["results"]
        if item["status"] == "open"
    )
    applicants = lydia.get(reverse("request-applicants", args=[open_request["id"]])).data
    assert applicants["count"] == 2
    scores = {
        item["full_name"]: (item["score"], item["review_count"]) for item in applicants["results"]
    }
    assert scores == {"Karim Mansouri": (4.5, 2), "Samir Ouali": (3.0, 1)}
    assert all(len(item["portfolio"]) == 1 for item in applicants["results"])

    karim = login("0555100011")
    profile_id = karim.get(reverse("worker-profile")).data["id"]
    public = karim.get(reverse("public-worker-profile", args=[profile_id]))
    assert public.data["score"] == 4.5 and public.data["review_count"] == 2
    reviews = karim.get(reverse("worker-reviews", args=[profile_id]))
    assert reviews.data["count"] == 2
