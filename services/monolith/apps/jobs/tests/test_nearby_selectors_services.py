import pytest
from sanaa_common.exceptions import NotFound

from apps.jobs import selectors, services
from apps.jobs.models import JobRequest

pytestmark = pytest.mark.django_db

# The worker of the approved_worker fixture lives here, with a 20 km search radius.
WORKER_LAT, WORKER_LNG = 36.7, 3.2


@pytest.fixture
def make_request(client_auth, trade_id):
    """Create an open request at (worker position + offset). 0.01 degree of latitude ~ 1.1 km."""

    def _make(lat_offset=0.0, lng_offset=0.0, trade=None, status=JobRequest.Status.OPEN):
        return JobRequest.objects.create(
            client_user_id=client_auth.user.id,
            trade_id=trade or trade_id,
            description="A job",
            latitude=f"{WORKER_LAT + lat_offset:.6f}",
            longitude=f"{WORKER_LNG + lng_offset:.6f}",
            general_area="Somewhere",
            status=status,
            moderation_status=JobRequest.ModerationStatus.APPROVED,
        )

    return _make


def nearby(trade_id, radius_km=20):
    return selectors.list_nearby_requests(
        trade_ids=[trade_id], latitude=WORKER_LAT, longitude=WORKER_LNG, radius_km=radius_km
    )


# ---- selector: list_nearby_requests ----
def test_requests_inside_the_radius_are_found_closest_first(make_request, trade_id):
    far = make_request(lat_offset=0.10)  # ~11 km
    close = make_request(lat_offset=0.01)  # ~1 km
    middle = make_request(lat_offset=0.05)  # ~5.5 km
    assert nearby(trade_id) == [close, middle, far]


def test_request_outside_the_radius_is_not_found(make_request, trade_id):
    make_request(lat_offset=0.30)  # ~33 km, radius is 20
    assert nearby(trade_id) == []


def test_request_in_the_corner_of_the_square_but_outside_the_circle(make_request, trade_id):
    # The database filter uses a square around the circle. This point is inside the square
    # but ~27 km away, so the exact distance check must remove it.
    make_request(lat_offset=0.17, lng_offset=0.21)
    assert nearby(trade_id) == []


def test_request_of_another_trade_is_not_found(make_request, trade_id, other_trade_id):
    make_request(lat_offset=0.01, trade=other_trade_id)
    assert nearby(trade_id) == []


@pytest.mark.parametrize(
    "status", [JobRequest.Status.WORKER_CONFIRMED, JobRequest.Status.COMPLETED]
)
def test_request_that_is_not_open_is_not_found(make_request, trade_id, status):
    make_request(lat_offset=0.01, status=status)
    assert nearby(trade_id) == []


def test_several_trades(make_request, trade_id, other_trade_id):
    a = make_request(lat_offset=0.01)
    b = make_request(lat_offset=0.02, trade=other_trade_id)
    found = selectors.list_nearby_requests(
        trade_ids=[trade_id, other_trade_id],
        latitude=WORKER_LAT,
        longitude=WORKER_LNG,
        radius_km=20,
    )
    assert found == [a, b]


# ---- service: list_nearby_requests_for_worker ----
def test_service_uses_the_worker_profile(approved_worker, make_request):
    inside = make_request(lat_offset=0.05)  # ~5.5 km, profile radius is 20
    make_request(lat_offset=0.30)  # ~33 km
    found = services.list_nearby_requests_for_worker(worker_user_id=approved_worker.user.id)
    assert found == [inside]


def test_service_radius_km_replaces_the_profile_radius(approved_worker, make_request):
    close = make_request(lat_offset=0.01)  # ~1 km
    far = make_request(lat_offset=0.30)  # ~33 km
    worker_id = approved_worker.user.id
    assert services.list_nearby_requests_for_worker(worker_user_id=worker_id, radius_km=2) == [
        close
    ]
    assert services.list_nearby_requests_for_worker(worker_user_id=worker_id, radius_km=50) == [
        close,
        far,
    ]


def test_service_only_shows_the_worker_trades(wrong_trade_worker, make_request):
    make_request(lat_offset=0.01)  # trade_id, the worker has other_trade_id
    assert services.list_nearby_requests_for_worker(worker_user_id=wrong_trade_worker.user.id) == []


def test_service_worker_without_a_profile(worker_auth):
    with pytest.raises(NotFound):
        services.list_nearby_requests_for_worker(worker_user_id=worker_auth.user.id)
