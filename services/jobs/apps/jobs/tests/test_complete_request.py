import pytest
from django.urls import reverse
from sanaa_common.exceptions import Conflict, Forbidden, NotFound

from apps.jobs import selectors, services
from apps.jobs.models import Application, JobRequest

pytestmark = pytest.mark.django_db


@pytest.fixture
def confirmed_request(open_request, client_auth, approved_worker):
    """open_request with approved_worker applied and confirmed (task C3.1)."""
    application = services.apply_to_request(
        request_id=open_request.id, worker_user_id=approved_worker.user.id
    )
    services.confirm_worker(
        request_id=open_request.id,
        application_id=application.id,
        client_user_id=client_auth.user.id,
    )
    open_request.refresh_from_db()
    return open_request


def complete(job_request, client):
    return services.complete_request(request_id=job_request.id, client_user_id=client.user.id)


# ---- service: complete_request ----
def test_owner_completes_a_confirmed_request(confirmed_request, client_auth):
    done = complete(confirmed_request, client_auth)
    assert done.status == JobRequest.Status.COMPLETED
    assert done.completed_at is not None
    assert done.completed_at >= done.confirmed_at
    confirmed_request.refresh_from_db()
    assert confirmed_request.status == JobRequest.Status.COMPLETED


def test_open_request_cannot_be_completed(open_request, client_auth):
    with pytest.raises(Conflict) as error:
        complete(open_request, client_auth)
    assert "Confirm a worker" in error.value.message
    open_request.refresh_from_db()
    assert open_request.status == JobRequest.Status.OPEN
    assert open_request.completed_at is None


def test_cannot_complete_twice(confirmed_request, client_auth):
    complete(confirmed_request, client_auth)
    with pytest.raises(Conflict) as error:
        complete(confirmed_request, client_auth)
    assert "already completed" in error.value.message


def test_only_the_owner_can_complete(confirmed_request, other_client_auth):
    with pytest.raises(Forbidden):
        complete(confirmed_request, other_client_auth)
    confirmed_request.refresh_from_db()
    assert confirmed_request.status == JobRequest.Status.WORKER_CONFIRMED


def test_unknown_request(client_auth):
    with pytest.raises(NotFound):
        services.complete_request(request_id=999_999, client_user_id=client_auth.user.id)


def test_applications_do_not_change(confirmed_request, client_auth, approved_worker):
    complete(confirmed_request, client_auth)
    application = Application.objects.get(request=confirmed_request)
    assert application.status == Application.Status.CONFIRMED


# ---- selector for other modules: get_confirmed_worker ----
def test_get_confirmed_worker(confirmed_request, open_request, approved_worker, request_data):
    assert selectors.get_confirmed_worker(request_id=confirmed_request.id) == (
        approved_worker.user.id
    )
    other = services.create_request(client_user_id=confirmed_request.client_user_id, **request_data)
    assert selectors.get_confirmed_worker(request_id=other.id) is None
    assert selectors.get_confirmed_worker(request_id=999_999) is None


# ---- API: POST requests/{id}/complete ----
def login(api_client, auth):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {auth.access}")


def url(request_id: int) -> str:
    return reverse("request-complete", kwargs={"request_id": request_id})


def test_api_owner_completes(api_client, client_auth, confirmed_request):
    login(api_client, client_auth)
    response = api_client.post(url(confirmed_request.id))
    assert response.status_code == 200, response.data
    assert response.data["status"] == "completed"
    assert response.data["completed_at"] is not None


def test_api_the_other_endpoints_show_completed(
    api_client, client_auth, approved_worker, confirmed_request
):
    login(api_client, client_auth)
    api_client.post(url(confirmed_request.id))
    detail = api_client.get(
        reverse("request-detail", kwargs={"request_id": confirmed_request.id})
    ).data
    assert detail["status"] == "completed" and detail["completed_at"] is not None
    assert detail["confirmed_worker"]["worker_user_id"] == approved_worker.user.id
    mine = api_client.get(reverse("request-mine")).data["results"]
    assert mine[0]["status"] == "completed"
    login(api_client, approved_worker)
    applications = api_client.get(reverse("application-mine")).data["results"]
    assert applications[0]["request_status"] == "completed"
    assert applications[0]["status"] == "confirmed"


def test_api_errors(
    api_client, client_auth, other_client_auth, approved_worker, open_request, confirmed_request
):
    login(api_client, other_client_auth)
    assert api_client.post(url(confirmed_request.id)).status_code == 403
    login(api_client, approved_worker)  # the worker cannot mark the job as done
    assert api_client.post(url(confirmed_request.id)).status_code == 403
    login(api_client, client_auth)
    assert api_client.post(url(999_999)).status_code == 404
    first = api_client.post(url(confirmed_request.id))
    assert first.status_code == 200
    again = api_client.post(url(confirmed_request.id))
    assert again.status_code == 409
    assert again.data == {"message": "This request is already completed."}


def test_api_open_request_gives_409(api_client, client_auth, request_data):
    login(api_client, client_auth)
    created = api_client.post(reverse("request-create"), request_data, format="json").data
    response = api_client.post(url(created["id"]))
    assert response.status_code == 409
    assert response.data == {"message": "Confirm a worker before marking the job as completed."}


def test_api_needs_login(api_client, confirmed_request):
    assert api_client.post(url(confirmed_request.id)).status_code == 401
