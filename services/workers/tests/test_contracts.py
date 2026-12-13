"""M3.5, provider side: every internal endpoint of workers answers what its contract says.

Jobs reads these answers in apps/jobs/clients.py; its consumer tests use the examples of the
same schemas (libs/sanaa_common/sanaa_common/contracts/). A renamed field fails here and
there.
"""

import pytest
from rest_framework.test import APIClient
from sanaa_common import contracts

from tests.helpers import actor, make_post, make_profile, plumber_id, staff_actor

pytestmark = pytest.mark.django_db


@pytest.fixture
def service(settings) -> APIClient:
    settings.INTERNAL_SERVICE_TOKEN = "test-service-token"
    client = APIClient()
    client.credentials(HTTP_X_SERVICE_TOKEN="test-service-token")
    return client


@pytest.fixture
def karim():
    """A worker with an approved post (3 photos), a pending post, and no review yet."""
    staff = staff_actor()
    worker = actor("worker", "0555000002", "Karim Plumber")
    worker.profile = make_profile(worker)
    post = make_post(worker)
    staff.post(f"/api/v1/staff/posts/{post['id']}/approve")
    make_post(worker, title="Pending")
    return worker


def answer(response, status=200):
    assert response.status_code == status, response.content
    return response.json()


def test_trades_exists(service):
    data = answer(service.get("/internal/trades/exists", {"ids": f"{plumber_id()},999999"}))
    contracts.validate("trades_exists", data)
    assert data == {"existing": [plumber_id()]}


def test_can_apply(service, karim):
    url = f"/internal/workers/{karim.user_id}/can-apply"
    contracts.validate("can_apply", answer(service.get(url, {"trade_id": plumber_id()})))
    contracts.validate("can_apply", answer(service.get(url, {"trade_id": 999999})))


def test_search_area(service, karim):
    data = answer(service.get(f"/internal/workers/{karim.user_id}/search-area"))
    contracts.validate("search_area", data)
    # no profile: 404, which the client reads as "no area" (not a contract answer)
    assert service.get("/internal/workers/999999/search-area").status_code == 404


def test_profiles_without_and_with_reviews(service, karim):
    data = answer(service.get("/internal/workers/profiles", {"ids": f"{karim.user_id},999999"}))
    contracts.validate("profiles", data)
    assert data[0]["score"] is None and len(data[0]["portfolio"]) == 1  # approved post only

    service.post(f"/internal/workers/{karim.user_id}/score-update", {"rating": 4}, format="json")
    data = answer(service.get("/internal/workers/profiles", {"ids": str(karim.user_id)}))
    contracts.validate("profiles", data)
    assert data[0]["score"] == 4.0


def test_an_empty_profiles_answer(service):
    contracts.validate("profiles", answer(service.get("/internal/workers/profiles", {"ids": "1"})))


def test_profile_user(service, karim):
    url = f"/internal/workers/profiles/{karim.profile['id']}/user"
    data = answer(service.get(url))
    contracts.validate("profile_user", data)
    assert data == {"user_id": karim.user_id}


def test_score_update_accepts_the_contract_body_and_answers_its_contract(service, karim):
    body = contracts.examples("score_update_request")[0]
    contracts.validate("score_update_request", body)
    url = f"/internal/workers/{karim.user_id}/score-update"
    contracts.validate("score_update", answer(service.post(url, body, format="json")))
