from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.jobs import selectors, services
from apps.jobs.models import Application, JobRequest
from apps.workers import services as worker_services

from .factories import approve

pytestmark = pytest.mark.django_db

URL = "application-mine"


def login(api_client, auth):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {auth.access}")


@pytest.fixture
def second_request(client_auth, request_data):
    return approve(
        services.create_request(
            client_user_id=client_auth.user.id, **{**request_data, "general_area": "Kouba"}
        )
    )


@pytest.fixture
def my_two_applications(approved_worker, open_request, second_request):
    first = services.apply_to_request(
        request_id=open_request.id, worker_user_id=approved_worker.user.id
    )
    second = services.apply_to_request(
        request_id=second_request.id, worker_user_id=approved_worker.user.id
    )
    return first, second


@pytest.fixture
def someone_elses_application(other_worker_auth, open_request, trade_id):
    worker_services.create_profile(
        roles=["worker"],
        user_id=other_worker_auth.user.id,
        base_latitude=Decimal("36.7"),
        base_longitude=Decimal("3.2"),
        search_radius_km=10,
        trade_ids=[trade_id],
    )
    return services.apply_to_request(
        request_id=open_request.id, worker_user_id=other_worker_auth.user.id
    )


# ---- selector ----
def test_selector_returns_only_my_applications_newest_first(
    approved_worker, my_two_applications, someone_elses_application
):
    first, second = my_two_applications
    found = list(selectors.list_applications_for_worker(worker_user_id=approved_worker.user.id))
    assert found == [second, first]


def test_selector_loads_the_requests_in_one_query(approved_worker, my_two_applications):
    with CaptureQueriesContext(connection) as queries:
        areas = [
            a.request.general_area
            for a in selectors.list_applications_for_worker(worker_user_id=approved_worker.user.id)
        ]
    assert sorted(areas) == ["Bab Ezzouar", "Kouba"]
    assert len(queries) == 1  # no extra query per application


# ---- API ----
def test_worker_sees_own_applications(
    api_client, approved_worker, my_two_applications, someone_elses_application
):
    login(api_client, approved_worker)
    response = api_client.get(reverse(URL))
    assert response.status_code == 200
    assert response.data["count"] == 2
    newest = response.data["results"][0]
    assert newest["id"] == my_two_applications[1].id
    assert newest["status"] == "applied"
    assert newest["request_general_area"] == "Kouba"
    assert newest["request_status"] == "open"
    assert "latitude" not in str(response.data) and "longitude" not in str(response.data)


def test_status_changes_are_visible(api_client, approved_worker, my_two_applications):
    first, second = my_two_applications
    Application.objects.filter(id=first.id).update(status=Application.Status.CONFIRMED)
    JobRequest.objects.filter(id=first.request_id).update(status=JobRequest.Status.WORKER_CONFIRMED)
    Application.objects.filter(id=second.id).update(status=Application.Status.NOT_SELECTED)
    login(api_client, approved_worker)
    results = {r["id"]: r for r in api_client.get(reverse(URL)).data["results"]}
    assert results[first.id]["status"] == "confirmed"
    assert results[first.id]["request_status"] == "worker_confirmed"
    assert results[second.id]["status"] == "not_selected"


def test_worker_without_applications_gets_an_empty_list(api_client, worker_auth):
    login(api_client, worker_auth)
    response = api_client.get(reverse(URL))
    assert response.status_code == 200
    assert response.data["count"] == 0


def test_pagination(api_client, approved_worker, my_two_applications):
    login(api_client, approved_worker)
    page = api_client.get(reverse(URL), {"limit": 1}).data
    assert page["count"] == 2 and len(page["results"]) == 1 and page["next"] is not None


def test_client_cannot_use_it(api_client, client_auth):
    login(api_client, client_auth)
    assert api_client.get(reverse(URL)).status_code == 403


def test_needs_login(api_client):
    assert api_client.get(reverse(URL)).status_code == 401
