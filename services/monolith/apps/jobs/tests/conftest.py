from decimal import Decimal

import pytest

from apps.accounts import services as account_services
from apps.jobs import services as job_services
from apps.jobs.tests.factories import approve
from apps.workers import selectors as worker_selectors
from apps.workers import services as worker_services

PASSWORD = "Str0ng-Pass-2026"


@pytest.fixture(autouse=True)
def media_in_tmp(settings, tmp_path):
    """Uploaded test photos go to a temporary folder, not to the real media folder."""
    settings.MEDIA_ROOT = tmp_path


def _register(role: str, phone: str):
    return account_services.register_user(
        full_name=f"Test {role}", password=PASSWORD, role=role, phone=phone
    )


@pytest.fixture
def client_auth():
    """A registered client: .user and .access (the JWT)."""
    return _register("client", "0555000001")


@pytest.fixture
def other_client_auth():
    return _register("client", "0555000002")


@pytest.fixture
def worker_auth():
    return _register("worker", "0555000003")


@pytest.fixture
def other_worker_auth():
    return _register("worker", "0555000004")


@pytest.fixture
def trade_id() -> int:
    """A real trade, created by the workers data migration (task B1.2)."""
    return worker_selectors.list_trades()[0].id


@pytest.fixture
def other_trade_id() -> int:
    return worker_selectors.list_trades()[1].id


def _make_profile(user_id: int, trade_ids: list[int]):
    return worker_services.create_profile(
        roles=["worker"],
        user_id=user_id,
        base_latitude=Decimal("36.700000"),
        base_longitude=Decimal("3.200000"),
        search_radius_km=20,
        trade_ids=trade_ids,
    )


@pytest.fixture
def approved_worker(worker_auth, trade_id):
    """A worker whose profile has the trade of open_request. Returns the auth (.user, .access)."""
    _make_profile(worker_auth.user.id, [trade_id])
    return worker_auth


@pytest.fixture
def wrong_trade_worker(other_worker_auth, other_trade_id):
    """A worker whose profile has another trade than open_request."""
    _make_profile(other_worker_auth.user.id, [other_trade_id])
    return other_worker_auth


@pytest.fixture
def request_data(trade_id):
    return {
        "trade_id": trade_id,
        "description": "The kitchen tap is leaking.",
        "latitude": "36.713400",
        "longitude": "3.181200",
        "general_area": "Bab Ezzouar",
    }


@pytest.fixture
def open_request(client_auth, request_data):
    """An open, approved job request created by client_auth, in the trade trade_id."""
    return approve(job_services.create_request(client_user_id=client_auth.user.id, **request_data))
