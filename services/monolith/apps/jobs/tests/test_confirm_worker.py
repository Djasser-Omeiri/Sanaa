from decimal import Decimal

import pytest
from django.urls import reverse
from sanaa_common.exceptions import Conflict, Forbidden, NotFound

from apps.jobs import services
from apps.jobs.models import Application, JobRequest
from apps.workers import services as worker_services

from .factories import approve

pytestmark = pytest.mark.django_db


def make_worker_with_trade(auth, trade_id):
    worker_services.create_profile(
        roles=["worker"],
        user_id=auth.user.id,
        base_latitude=Decimal("36.7"),
        base_longitude=Decimal("3.2"),
        search_radius_km=10,
        trade_ids=[trade_id],
    )
    return auth


@pytest.fixture
def third_worker_auth():
    from apps.accounts import services as account_services

    return account_services.register_user(
        full_name="Third worker", password="Str0ng-Pass-2026", role="worker", phone="0555000005"
    )


@pytest.fixture
def three_applications(
    open_request, approved_worker, other_worker_auth, third_worker_auth, trade_id
):
    """Three workers applied to open_request (owned by client_auth)."""
    make_worker_with_trade(other_worker_auth, trade_id)
    make_worker_with_trade(third_worker_auth, trade_id)
    return [
        services.apply_to_request(request_id=open_request.id, worker_user_id=auth.user.id)
        for auth in (approved_worker, other_worker_auth, third_worker_auth)
    ]


def confirm(job_request, application, client):
    return services.confirm_worker(
        request_id=job_request.id, application_id=application.id, client_user_id=client.user.id
    )


def statuses(applications):
    return [Application.objects.get(id=a.id).status for a in applications]


# ---- service: confirm_worker ----
def test_confirm_one_worker(open_request, client_auth, three_applications):
    chosen = three_applications[1]
    confirmed = confirm(open_request, chosen, client_auth)
    assert confirmed.id == chosen.id
    assert statuses(three_applications) == ["not_selected", "confirmed", "not_selected"]
    open_request.refresh_from_db()
    assert open_request.status == JobRequest.Status.WORKER_CONFIRMED
    assert open_request.confirmed_at is not None


def test_cannot_confirm_twice(open_request, client_auth, three_applications):
    confirm(open_request, three_applications[0], client_auth)
    with pytest.raises(Conflict):
        confirm(open_request, three_applications[1], client_auth)
    assert statuses(three_applications) == ["confirmed", "not_selected", "not_selected"]


def test_completed_request_cannot_be_confirmed(open_request, client_auth, three_applications):
    JobRequest.objects.filter(id=open_request.id).update(status=JobRequest.Status.COMPLETED)
    with pytest.raises(Conflict):
        confirm(open_request, three_applications[0], client_auth)


def test_only_the_owner_can_confirm(open_request, other_client_auth, three_applications):
    with pytest.raises(Forbidden):
        confirm(open_request, three_applications[0], other_client_auth)
    assert statuses(three_applications) == ["applied", "applied", "applied"]


def test_unknown_request(client_auth, three_applications):
    with pytest.raises(NotFound):
        services.confirm_worker(
            request_id=999_999,
            application_id=three_applications[0].id,
            client_user_id=client_auth.user.id,
        )


def test_application_of_another_request_is_refused(
    open_request, client_auth, request_data, approved_worker, three_applications
):
    other_request = approve(
        services.create_request(client_user_id=client_auth.user.id, **request_data)
    )
    other_application = services.apply_to_request(
        request_id=other_request.id, worker_user_id=approved_worker.user.id
    )
    with pytest.raises(NotFound):
        confirm(open_request, other_application, client_auth)
    open_request.refresh_from_db()
    assert open_request.status == JobRequest.Status.OPEN


def test_nobody_can_apply_after_the_confirmation(
    open_request, client_auth, approved_worker, other_worker_auth, trade_id
):
    application = services.apply_to_request(
        request_id=open_request.id, worker_user_id=approved_worker.user.id
    )
    confirm(open_request, application, client_auth)
    # a second worker of the same trade arrives too late
    late_worker = make_worker_with_trade(other_worker_auth, trade_id)
    with pytest.raises(Conflict):
        services.apply_to_request(request_id=open_request.id, worker_user_id=late_worker.user.id)


def test_all_or_nothing_when_something_fails(
    open_request, client_auth, three_applications, monkeypatch
):
    """If saving the request fails at the end, the application changes are undone too."""

    def broken_save(self, *args, **kwargs):
        raise RuntimeError("database problem")

    monkeypatch.setattr(JobRequest, "save", broken_save)
    with pytest.raises(RuntimeError):
        confirm(open_request, three_applications[0], client_auth)
    monkeypatch.undo()
    assert statuses(three_applications) == ["applied", "applied", "applied"]
    open_request.refresh_from_db()
    assert open_request.status == JobRequest.Status.OPEN


# ---- API: POST requests/{id}/confirm/{application_id} ----
def login(api_client, auth):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {auth.access}")


def url(request_id: int, application_id: int) -> str:
    return reverse(
        "request-confirm", kwargs={"request_id": request_id, "application_id": application_id}
    )


def test_api_owner_confirms(api_client, client_auth, open_request, three_applications):
    login(api_client, client_auth)
    response = api_client.post(url(open_request.id, three_applications[2].id))
    assert response.status_code == 200, response.data
    assert response.data["application_status"] == "confirmed"
    assert response.data["request_status"] == "worker_confirmed"
    assert response.data["worker_user_id"] == three_applications[2].worker_user_id
    assert response.data["confirmed_at"] is not None


def test_api_the_other_endpoints_show_the_result(
    api_client, client_auth, approved_worker, open_request, three_applications
):
    login(api_client, client_auth)
    api_client.post(url(open_request.id, three_applications[0].id))
    # C2.5: the owner now sees the confirmed worker with the phone number
    detail = api_client.get(reverse("request-detail", kwargs={"request_id": open_request.id}))
    assert detail.data["confirmed_worker"]["worker_user_id"] == approved_worker.user.id
    assert detail.data["confirmed_worker"]["phone"] == "0555000003"
    # C2.3: the applicants list shows the new statuses
    applicants = api_client.get(
        reverse("request-applicants", kwargs={"request_id": open_request.id})
    ).data["results"]
    assert [a["status"] for a in applicants] == ["confirmed", "not_selected", "not_selected"]
    # C2.4: the worker sees "confirmed" in their own applications
    login(api_client, approved_worker)
    mine = api_client.get(reverse("application-mine")).data["results"]
    assert mine[0]["status"] == "confirmed" and mine[0]["request_status"] == "worker_confirmed"


def test_api_errors(
    api_client, client_auth, other_client_auth, approved_worker, open_request, three_applications
):
    first = three_applications[0]
    login(api_client, other_client_auth)
    assert api_client.post(url(open_request.id, first.id)).status_code == 403
    login(api_client, approved_worker)  # a worker cannot confirm anything
    assert api_client.post(url(open_request.id, first.id)).status_code == 403
    login(api_client, client_auth)
    assert api_client.post(url(999_999, first.id)).status_code == 404
    assert api_client.post(url(open_request.id, 999_999)).status_code == 404
    assert api_client.post(url(open_request.id, first.id)).status_code == 200
    second = api_client.post(url(open_request.id, three_applications[1].id))
    assert second.status_code == 409
    assert second.data == {"message": "A worker is already confirmed for this request."}


def test_api_needs_login(api_client, open_request, three_applications):
    assert api_client.post(url(open_request.id, three_applications[0].id)).status_code == 401
