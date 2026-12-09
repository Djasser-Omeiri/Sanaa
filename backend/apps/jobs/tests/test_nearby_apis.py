import pytest
from django.urls import reverse

from apps.jobs.models import JobRequest

pytestmark = pytest.mark.django_db

URL = "request-nearby"


def login(api_client, auth):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {auth.access}")


@pytest.fixture
def requests_around(client_auth, trade_id):
    """Three open requests near the worker (36.7, 3.2): ~1 km, ~5.5 km and ~33 km away."""
    made = []
    for lat in ("36.710000", "36.750000", "37.000000"):
        made.append(
            JobRequest.objects.create(
                client_user_id=client_auth.user.id,
                trade_id=trade_id,
                description="A job",
                latitude=lat,
                longitude="3.200000",
                general_area="Bab Ezzouar",
                moderation_status=JobRequest.ModerationStatus.APPROVED,
            )
        )
    return made


def test_worker_sees_nearby_requests_closest_first(api_client, approved_worker, requests_around):
    login(api_client, approved_worker)
    response = api_client.get(reverse(URL))
    assert response.status_code == 200
    assert response.data["count"] == 2  # the one ~33 km away is outside the 20 km radius
    ids = [r["id"] for r in response.data["results"]]
    assert ids == [requests_around[0].id, requests_around[1].id]


def test_exact_location_is_never_shown(api_client, approved_worker, requests_around):
    login(api_client, approved_worker)
    first = api_client.get(reverse(URL)).data["results"][0]
    assert "latitude" not in first and "longitude" not in first
    assert first["general_area"] == "Bab Ezzouar"


def test_radius_km_in_the_query(api_client, approved_worker, requests_around):
    login(api_client, approved_worker)
    assert api_client.get(reverse(URL), {"radius_km": 2}).data["count"] == 1
    assert api_client.get(reverse(URL), {"radius_km": 50}).data["count"] == 3


@pytest.mark.parametrize("bad", ["0", "-5", "abc"])
def test_bad_radius_gives_400(api_client, approved_worker, bad):
    login(api_client, approved_worker)
    response = api_client.get(reverse(URL), {"radius_km": bad})
    assert response.status_code == 400
    assert "radius_km" in response.data


def test_pagination_continues_in_distance_order(api_client, approved_worker, requests_around):
    login(api_client, approved_worker)
    page1 = api_client.get(reverse(URL), {"radius_km": 50, "limit": 2}).data
    page2 = api_client.get(reverse(URL), {"radius_km": 50, "limit": 2, "offset": 2}).data
    ids = [r["id"] for r in page1["results"] + page2["results"]]
    assert ids == [r.id for r in requests_around]


def test_worker_without_profile_gives_404(api_client, worker_auth):
    login(api_client, worker_auth)
    response = api_client.get(reverse(URL))
    assert response.status_code == 404
    assert response.data == {"message": "Create your worker profile first."}


def test_client_cannot_use_it(api_client, client_auth):
    login(api_client, client_auth)
    assert api_client.get(reverse(URL)).status_code == 403


def test_needs_login(api_client):
    assert api_client.get(reverse(URL)).status_code == 401
