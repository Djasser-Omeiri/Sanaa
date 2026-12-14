"""M3.2: the workers part of the story, through the workers service alone.

A worker makes a profile and a post, staff approve or reject it, clients search and open the
public page. The names come from auth in one batch call; nothing else is asked of another
service. A review changes the score through the review.created event (M4.6, the consumer is
tested in apps/workers/tests/test_consumer.py); the temporary endpoint is gone (M4.7).
"""

import pytest
from rest_framework.test import APIClient

from tests.helpers import actor, make_post, make_profile, plumber_id, staff_actor

pytestmark = pytest.mark.django_db
SCORE = "/internal/workers/{}/score-update"


def internal(settings) -> APIClient:
    client = APIClient()
    client.credentials(HTTP_X_SERVICE_TOKEN=settings.INTERNAL_SERVICE_TOKEN)
    return client


@pytest.fixture(autouse=True)
def service_token(settings):
    settings.INTERNAL_SERVICE_TOKEN = "test-service-token"


def test_profile_post_moderation_search_and_public_page(fake_auth):
    staff = staff_actor()
    worker = actor("worker", "0555000002", "Karim Plumber")
    client = actor("client", "0555000001", "Amine Client")

    profile = make_profile(worker)
    post = make_post(worker)
    public_posts = f"/api/v1/workers/{profile['id']}/posts"
    # Pending: the public does not see it, staff see it in the queue.
    assert client.get(public_posts).data == []
    queue = staff.get("/api/v1/staff/posts").data  # a plain list (GP task A2.2)
    assert [item["id"] for item in queue] == [post["id"]]

    approved = staff.post(f"/api/v1/staff/posts/{post['id']}/approve")
    assert approved.status_code == 200, approved.data
    assert [item["id"] for item in client.get(public_posts).data] == [post["id"]]

    # The client finds the worker nearby and opens the public page: the name comes from
    # auth (one batch call), never a phone number.
    fake_auth.calls.clear()
    found = client.get(
        "/api/v1/workers",
        {"trade": plumber_id(), "lat": "36.75", "lng": "3.05", "radius_km": 20},
    )
    assert found.status_code == 200, found.data
    assert [item["id"] for item in found.data["results"]] == [profile["id"]]
    assert fake_auth.calls == [("auth", "/internal/users")]
    page = client.get(f"/api/v1/workers/{profile['id']}")
    assert page.status_code == 200
    assert page.data["full_name"] == "Karim Plumber"
    assert len(page.data["portfolio"]) == 1
    assert worker.phone not in str(page.data)
    assert page.data["review_count"] == 0  # no review yet


def test_pending_portfolio_is_hidden_until_staff_approves_it_and_a_rejection_has_a_reason():
    staff = staff_actor()
    worker = actor("worker", "0555000002", "Karim Plumber")
    profile = make_profile(worker)
    post = make_post(worker, title="Pipes")
    public_posts = f"/api/v1/workers/{profile['id']}/posts"
    assert worker.get(public_posts).data == []

    reject = staff.post(
        f"/api/v1/staff/posts/{post['id']}/reject",
        {"rejection_reason": "Photos are too dark."},
        format="json",
    )
    assert reject.status_code == 200, reject.data
    own = worker.get("/api/v1/workers/me/posts").data["results"][0]
    assert own["moderation_status"] == "rejected"
    assert own["rejection_reason"] == "Photos are too dark."
    assert worker.get(public_posts).data == []


def test_only_staff_moderate_posts():
    worker = actor("worker", "0555000002", "Karim Plumber")
    make_profile(worker)
    post = make_post(worker)
    assert worker.get("/api/v1/staff/posts").status_code == 403
    assert worker.post(f"/api/v1/staff/posts/{post['id']}/approve").status_code == 403


def test_the_temporary_score_endpoint_is_gone(settings, fake_auth):
    """M4.7: jobs no longer updates a score by HTTP, so even a service with the right
    token finds no endpoint: the score changes only through review.created (M4.6)."""
    worker = actor("worker", "0555000002", "Karim Plumber")
    make_profile(worker)
    service = internal(settings)
    # The token and the /internal/ prefix work: the 404 below is the missing endpoint.
    assert service.get(f"/internal/workers/profiles?ids={worker.user_id}").status_code == 200
    answer = service.post(SCORE.format(worker.user_id), {"rating": 5}, format="json")
    assert answer.status_code == 404
