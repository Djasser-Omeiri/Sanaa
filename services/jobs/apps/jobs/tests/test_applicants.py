import pytest
from django.urls import reverse
from sanaa_common.exceptions import Forbidden, NotFound

from apps.jobs import services
from tests import fake_auth, fake_workers

from .factories import make_image

pytestmark = pytest.mark.django_db


def make_staff_user_id() -> int:
    """A staff user of the fake auth service (M3.1): in the real system staff come from the
    admin or "manage.py create_staff" in auth, never from registration."""
    staff = fake_auth.create_user(full_name="Staff", phone="0555000099", roles=["staff"])
    return staff.id


@pytest.fixture
def portfolio(approved_worker):
    """approved_worker gets one approved post and one pending post."""
    staff_id = make_staff_user_id()
    approved = fake_workers.create_post(
        user_id=approved_worker.user.id,
        title="New bathroom",
        description="Full bathroom renovation",
        photos=[make_image(f"{i}.png") for i in range(3)],
    )
    fake_workers.approve_post(roles=["staff"], post_id=approved.id, staff_user_id=staff_id)
    pending = fake_workers.create_post(
        user_id=approved_worker.user.id,
        title="Not checked yet",
        description="Waiting for staff",
        photos=[make_image(f"p{i}.png") for i in range(3)],
    )
    return {"approved": approved, "pending": pending}


@pytest.fixture
def two_applications(open_request, approved_worker, other_worker_auth, trade_id, portfolio):
    """approved_worker applies first, then other_worker_auth (same trade, no portfolio)."""
    from decimal import Decimal

    fake_workers.create_profile(
        roles=["worker"],
        user_id=other_worker_auth.user.id,
        base_latitude=Decimal("36.7"),
        base_longitude=Decimal("3.2"),
        search_radius_km=10,
        trade_ids=[trade_id],
    )
    first = services.apply_to_request(
        request_id=open_request.id, worker_user_id=approved_worker.user.id
    )
    second = services.apply_to_request(
        request_id=open_request.id, worker_user_id=other_worker_auth.user.id
    )
    return first, second


# ---- service: list_applicants ----
def test_owner_sees_applicants_first_applied_first(
    open_request, client_auth, two_applications, approved_worker, other_worker_auth
):
    applicants = services.list_applicants(
        request_id=open_request.id, client_user_id=client_auth.user.id
    )
    assert [a.worker_user_id for a in applicants] == [
        approved_worker.user.id,
        other_worker_auth.user.id,
    ]
    first = applicants[0]
    assert first.application_id == two_applications[0].id
    assert first.status == "applied"
    assert first.phone == "0555000003"  # the phone of the worker_auth fixture
    assert first.full_name == "Test worker"
    assert first.trades  # the trade names of the profile
    assert first.score is None and first.review_count == 0  # no review yet


def test_only_approved_posts_are_shown(open_request, client_auth, two_applications, portfolio):
    first = services.list_applicants(
        request_id=open_request.id, client_user_id=client_auth.user.id
    )[0]
    assert [post.id for post in first.portfolio] == [portfolio["approved"].id]
    assert len(first.portfolio[0].photos) == 3


def test_a_deleted_post_disappears_from_the_applicants(
    open_request, client_auth, two_applications, portfolio
):
    before = services.list_applicants(
        request_id=open_request.id, client_user_id=client_auth.user.id
    )
    assert [post.id for post in before[0].portfolio] == [portfolio["approved"].id]

    fake_workers.delete_post(post_id=portfolio["approved"].id)

    after = services.list_applicants(request_id=open_request.id, client_user_id=client_auth.user.id)
    assert after[0].portfolio == []


def test_request_without_applicants(open_request, client_auth):
    assert (
        services.list_applicants(request_id=open_request.id, client_user_id=client_auth.user.id)
        == []
    )


def test_another_client_cannot_see_the_applicants(open_request, other_client_auth):
    with pytest.raises(Forbidden):
        services.list_applicants(
            request_id=open_request.id, client_user_id=other_client_auth.user.id
        )


def test_unknown_request(client_auth):
    with pytest.raises(NotFound):
        services.list_applicants(request_id=999_999, client_user_id=client_auth.user.id)


# ---- API: GET requests/{id}/applications ----
def login(api_client, auth):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {auth.access}")


def url(request_id: int) -> str:
    return reverse("request-applicants", kwargs={"request_id": request_id})


def test_api_owner_gets_the_applicants(api_client, client_auth, open_request, two_applications):
    login(api_client, client_auth)
    response = api_client.get(url(open_request.id))
    assert response.status_code == 200
    assert response.data["count"] == 2
    first = response.data["results"][0]
    assert first["phone"] == "0555000003"
    assert first["portfolio"][0]["title"] == "New bathroom"
    assert first["portfolio"][0]["photos"][0]["image"].startswith("/api/v1/photos/post/")
    assert first["score"] is None and first["review_count"] == 0
    second = response.data["results"][1]
    assert second["portfolio"] == []


def test_api_other_client_gives_403(api_client, other_client_auth, open_request):
    login(api_client, other_client_auth)
    response = api_client.get(url(open_request.id))
    assert response.status_code == 403
    assert "message" in response.data


def test_api_worker_gives_403(api_client, approved_worker, open_request, two_applications):
    # a worker must never see the other applicants or their phone numbers
    login(api_client, approved_worker)
    assert api_client.get(url(open_request.id)).status_code == 403


def test_api_unknown_request_gives_404(api_client, client_auth):
    login(api_client, client_auth)
    assert api_client.get(url(999_999)).status_code == 404


def test_api_needs_login(api_client, open_request):
    assert api_client.get(url(open_request.id)).status_code == 401


# ---- score and review count (task B3.1) ----
def test_applicants_show_the_worker_score(
    api_client, open_request, client_auth, two_applications, approved_worker
):
    for rating in (5, 4, 4):  # what the reviews module (task B3.3) will do after each review
        fake_workers.update_score(user_id=approved_worker.user.id, rating=rating)

    applicants = services.list_applicants(
        request_id=open_request.id, client_user_id=client_auth.user.id
    )
    assert applicants[0].score == 4.33  # (5 + 4 + 4) / 3, rounded to 2 decimals
    assert applicants[0].review_count == 3
    assert applicants[1].score is None and applicants[1].review_count == 0  # no review yet

    login(api_client, client_auth)
    first = api_client.get(url(open_request.id)).data["results"][0]
    assert first["score"] == 4.33 and first["review_count"] == 3
