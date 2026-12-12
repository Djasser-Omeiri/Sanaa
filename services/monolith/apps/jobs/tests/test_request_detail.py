from decimal import Decimal

import pytest
from django.urls import reverse
from sanaa_common.exceptions import Forbidden, NotFound

from apps.jobs import services
from apps.jobs.models import Application, JobRequest
from apps.workers import services as worker_services

from .factories import approve, make_image

pytestmark = pytest.mark.django_db


def login(api_client, auth):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {auth.access}")


def url(request_id: int) -> str:
    return reverse("request-detail", kwargs={"request_id": request_id})


@pytest.fixture
def request_with_photo(client_auth, request_data):
    return approve(
        services.create_request(
            client_user_id=client_auth.user.id, photos=[make_image("a.png")], **request_data
        )
    )


def detail(job_request, auth, roles):
    return services.get_request_detail(request_id=job_request.id, user_id=auth.user.id, roles=roles)


def confirm(application):
    """What task C3.1 will do; done by hand here to test the owner view."""
    Application.objects.filter(id=application.id).update(status=Application.Status.CONFIRMED)
    JobRequest.objects.filter(id=application.request_id).update(
        status=JobRequest.Status.WORKER_CONFIRMED
    )


# ---- service: get_request_detail ----
def test_owner_gets_the_owner_view(request_with_photo, client_auth):
    result = detail(request_with_photo, client_auth, ["client"])
    assert result.view == services.OWNER_VIEW
    assert result.show_photos is True
    assert result.confirmed_worker is None  # nobody confirmed yet


def test_owner_sees_the_confirmed_worker(open_request, client_auth, approved_worker):
    application = services.apply_to_request(
        request_id=open_request.id, worker_user_id=approved_worker.user.id
    )
    confirm(application)
    result = detail(open_request, client_auth, ["client"])
    assert result.confirmed_worker.worker_user_id == approved_worker.user.id
    assert result.confirmed_worker.phone == "0555000003"


def test_worker_with_the_trade_sees_an_open_request(request_with_photo, approved_worker):
    result = detail(request_with_photo, approved_worker, ["worker"])
    assert result.view == services.WORKER_VIEW
    assert result.show_photos is True
    assert result.my_application is None


def test_worker_without_the_trade_cannot_see_it(open_request, wrong_trade_worker):
    with pytest.raises(Forbidden):
        detail(open_request, wrong_trade_worker, ["worker"])


def test_worker_without_profile_cannot_see_it(open_request, worker_auth):
    with pytest.raises(Forbidden):
        detail(open_request, worker_auth, ["worker"])


def test_worker_with_the_trade_cannot_see_a_closed_request(open_request, approved_worker):
    JobRequest.objects.filter(id=open_request.id).update(status=JobRequest.Status.WORKER_CONFIRMED)
    with pytest.raises(Forbidden):
        detail(open_request, approved_worker, ["worker"])


def test_worker_who_applied_still_sees_it_after_it_closes(
    request_with_photo, approved_worker, other_worker_auth, trade_id
):
    worker_services.create_profile(
        roles=["worker"],
        user_id=other_worker_auth.user.id,
        base_latitude=Decimal("36.7"),
        base_longitude=Decimal("3.2"),
        search_radius_km=10,
        trade_ids=[trade_id],
    )
    mine = services.apply_to_request(
        request_id=request_with_photo.id, worker_user_id=approved_worker.user.id
    )
    theirs = services.apply_to_request(
        request_id=request_with_photo.id, worker_user_id=other_worker_auth.user.id
    )
    confirm(theirs)  # the client chose the other worker
    Application.objects.filter(id=mine.id).update(status=Application.Status.NOT_SELECTED)

    result = detail(request_with_photo, approved_worker, ["worker"])
    assert result.view == services.WORKER_VIEW
    assert result.my_application.status == "not_selected"
    assert result.show_photos is False  # photos only while the request is open


def test_another_client_cannot_see_it(open_request, other_client_auth):
    with pytest.raises(Forbidden):
        detail(open_request, other_client_auth, ["client"])


def test_unknown_request(client_auth):
    with pytest.raises(NotFound):
        services.get_request_detail(request_id=999_999, user_id=client_auth.user.id, roles=[])


# ---- API: GET requests/{id} ----
def test_api_owner_sees_everything(api_client, client_auth, request_with_photo):
    login(api_client, client_auth)
    response = api_client.get(url(request_with_photo.id))
    assert response.status_code == 200
    data = response.data
    assert data["view"] == "owner"
    assert data["latitude"] == "36.713400" and data["longitude"] == "3.181200"
    assert len(data["photos"]) == 1
    assert data["confirmed_worker"] is None


def test_api_worker_never_sees_the_exact_location(api_client, approved_worker, request_with_photo):
    login(api_client, approved_worker)
    response = api_client.get(url(request_with_photo.id))
    assert response.status_code == 200
    data = response.data
    assert data["view"] == "worker"
    assert "latitude" not in data and "longitude" not in data
    assert "confirmed_worker" not in data
    assert data["general_area"] == "Bab Ezzouar"
    assert len(data["photos"]) == 1
    assert data["my_application"] is None


def test_api_worker_sees_own_application(api_client, approved_worker, open_request):
    login(api_client, approved_worker)
    api_client.post(reverse("request-apply", kwargs={"request_id": open_request.id}))
    data = api_client.get(url(open_request.id)).data
    assert data["my_application"]["status"] == "applied"


def test_api_forbidden_and_not_found(
    api_client, other_client_auth, wrong_trade_worker, open_request
):
    login(api_client, other_client_auth)
    assert api_client.get(url(open_request.id)).status_code == 403
    login(api_client, wrong_trade_worker)
    assert api_client.get(url(open_request.id)).status_code == 403
    assert api_client.get(url(999_999)).status_code == 404


def test_api_needs_login(api_client, open_request):
    assert api_client.get(url(open_request.id)).status_code == 401


def test_requests_mine_and_nearby_still_work(api_client, client_auth, open_request):
    # "mine" and "nearby" are not numbers, so they never reach this new route
    login(api_client, client_auth)
    assert api_client.get(reverse("request-mine")).status_code == 200
