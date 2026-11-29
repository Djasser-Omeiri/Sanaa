import pytest
from django.urls import reverse

from apps.jobs.models import Application

pytestmark = pytest.mark.django_db


def login(api_client, auth):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {auth.access}")


def apply_url(request_id: int) -> str:
    return reverse("request-apply", kwargs={"request_id": request_id})


def test_worker_can_apply(api_client, approved_worker, open_request):
    login(api_client, approved_worker)
    response = api_client.post(apply_url(open_request.id))
    assert response.status_code == 201, response.data
    assert response.data["request_id"] == open_request.id
    assert response.data["status"] == "applied"
    assert Application.objects.get().worker_user_id == approved_worker.user.id


def test_apply_twice_gives_409(api_client, approved_worker, open_request):
    login(api_client, approved_worker)
    api_client.post(apply_url(open_request.id))
    response = api_client.post(apply_url(open_request.id))
    assert response.status_code == 409
    assert response.data == {"message": "You already applied to this request."}


def test_unknown_request_gives_404(api_client, approved_worker):
    login(api_client, approved_worker)
    assert api_client.post(apply_url(999_999)).status_code == 404


def test_closed_request_gives_409(api_client, approved_worker, open_request):
    open_request.status = "worker_confirmed"
    open_request.save()
    login(api_client, approved_worker)
    assert api_client.post(apply_url(open_request.id)).status_code == 409


def test_worker_without_the_trade_gives_403(api_client, wrong_trade_worker, open_request):
    login(api_client, wrong_trade_worker)
    response = api_client.post(apply_url(open_request.id))
    assert response.status_code == 403
    assert "trade" in response.data["message"]


def test_client_cannot_apply(api_client, client_auth, open_request):
    login(api_client, client_auth)
    assert api_client.post(apply_url(open_request.id)).status_code == 403


def test_apply_needs_login(api_client, open_request):
    assert api_client.post(apply_url(open_request.id)).status_code == 401
