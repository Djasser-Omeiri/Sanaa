"""M3.3: the clients of jobs over real HTTP, mocked with `responses`.

The autouse `fake_services` fixture replaces the calls with in-memory fakes for the other
tests. Here the `http` fixture puts the real calls layer back and `responses` plays the other
services, so the URL, the timeout and the "a write is sent once" rule are checked end to end.
"""

import re

import pytest
import requests
import responses
from django.urls import reverse
from sanaa_common.exceptions import ServiceUnavailable

from apps.jobs import clients, services
from apps.jobs.models import Application, JobRequest

WORKERS = "http://workers.test:8002"
AUTH = "http://auth.test:8001"
MESSAGE = {"message": "The workers service is not available. Try again later."}


@pytest.fixture
def http(fake_services, monkeypatch, settings):
    """The real calls layer, with `responses` in place of auth and workers.

    `fake_services` is requested first, then its patches are undone: the real
    sanaa_common.calls functions are back, and `responses` intercepts their HTTP.
    """
    monkeypatch.undo()
    settings.SERVICE_URLS = {"auth": AUTH, "workers": WORKERS}
    with responses.RequestsMock() as mock:
        yield mock


def login(api_client, auth):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {auth.access}")


# ---- a service that is down or too slow: the page answers 503 ----
@pytest.mark.django_db
def test_workers_down_gives_503_with_the_message(http, api_client, client_auth, request_data):
    http.add(
        http.GET,
        re.compile(rf"^{WORKERS}/internal/trades/exists.*"),
        body=requests.ConnectionError("down"),
    )
    login(api_client, client_auth)

    response = api_client.post(reverse("request-create"), request_data, format="json")

    assert response.status_code == 503
    assert response.json() == MESSAGE


@pytest.mark.django_db
def test_workers_timeout_gives_503(http, api_client, client_auth, request_data):
    http.add(
        http.GET,
        re.compile(rf"^{WORKERS}/internal/trades/exists.*"),
        body=requests.Timeout("too slow"),
    )
    login(api_client, client_auth)

    response = api_client.post(reverse("request-create"), request_data, format="json")

    assert response.status_code == 503
    assert response.json() == MESSAGE


# ---- 404 means "none", not an error ----
def test_a_404_on_the_search_area_gives_no_area(http):
    http.add(http.GET, f"{WORKERS}/internal/workers/7/search-area", status=404)

    assert clients.get_search_area(user_id=7) is None


# ---- a write is never sent twice ----
def test_a_failed_write_is_sent_exactly_once(http):
    http.add(
        http.POST,
        f"{WORKERS}/internal/workers/7/score-update",
        body=requests.ConnectionError("down"),
    )

    with pytest.raises(ServiceUnavailable):
        clients.update_worker_score(user_id=7, rating=5)

    assert len(http.calls) == 1  # no retry: a write that may have happened is not sent again


# ---- the applicants list asks once for the users and once for the profiles ----
@pytest.mark.django_db
def test_applicants_list_makes_one_get_users_and_one_get_profiles(http, client_auth, trade_id):
    job_request = JobRequest.objects.create(
        client_user_id=client_auth.user.id,
        trade_id=trade_id,
        description="The kitchen tap is leaking.",
        latitude="36.713400",
        longitude="3.181200",
        general_area="Bab Ezzouar",
    )
    Application.objects.create(request=job_request, worker_user_id=11)
    Application.objects.create(request=job_request, worker_user_id=22)

    http.add(
        http.GET,
        re.compile(rf"^{AUTH}/internal/users.*"),
        json=[
            {"id": 11, "full_name": "Worker 11", "phone": "0555000111"},
            {"id": 22, "full_name": "Worker 22", "phone": "0555000222"},
        ],
    )
    http.add(http.GET, re.compile(rf"^{WORKERS}/internal/workers/profiles.*"), json=[])

    applicants = services.list_applicants(
        request_id=job_request.id, client_user_id=client_auth.user.id
    )

    assert {applicant.worker_user_id for applicant in applicants} == {11, 22}
    called = [call.request.url.split("?")[0] for call in http.calls]
    assert called == [f"{AUTH}/internal/users", f"{WORKERS}/internal/workers/profiles"]
