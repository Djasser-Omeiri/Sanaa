from types import SimpleNamespace

import pytest
from django.apps import apps
from django.urls import reverse
from sanaa_common.exceptions import ApplicationError, Conflict, Forbidden

from apps.accounts import services as account_services
from apps.jobs import services
from apps.jobs.models import JobRequest

from .factories import make_image

pytestmark = pytest.mark.django_db

PENDING = JobRequest.ModerationStatus.PENDING
APPROVED = JobRequest.ModerationStatus.APPROVED
REJECTED = JobRequest.ModerationStatus.REJECTED


def login(api_client, auth):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {auth.access}")


@pytest.fixture
def staff_auth():
    """Staff accounts are made in the Django admin, so the test builds one directly
    (get_model avoids importing another module's models)."""
    User = apps.get_model("accounts", "User")
    Role = apps.get_model("accounts", "Role")
    staff = User.objects.create_user(full_name="Staff", password="x", phone="0555000098")
    staff.roles.add(Role.objects.get(name="staff"))
    access, _ = account_services.issue_tokens(user=staff)
    return SimpleNamespace(user=staff, access=access)


@pytest.fixture
def pending_request(client_auth, request_data):
    """A request just published by client_auth: it waits for the staff."""
    return services.create_request(client_user_id=client_auth.user.id, **request_data)


def detail_url(request_id: int) -> str:
    return reverse("request-detail", kwargs={"request_id": request_id})


def staff_url(name: str, request_id: int) -> str:
    return reverse(name, kwargs={"request_id": request_id})


def edit_data(request_data, **over) -> dict:
    return {**request_data, "description": "The tap leaks under the sink.", **over}


# ---- a new request is pending, and hidden from workers ----
def test_new_request_is_pending(pending_request):
    assert pending_request.moderation_status == PENDING
    assert pending_request.status == JobRequest.Status.OPEN


def test_pending_request_is_not_in_nearby(api_client, approved_worker, pending_request):
    login(api_client, approved_worker)
    response = api_client.get(reverse("request-nearby"))
    assert response.status_code == 200
    assert pending_request.id not in [item["id"] for item in response.data["results"]]


def test_worker_cannot_open_a_pending_request(api_client, approved_worker, pending_request):
    login(api_client, approved_worker)
    assert api_client.get(detail_url(pending_request.id)).status_code == 403


def test_worker_cannot_apply_to_a_pending_request(api_client, approved_worker, pending_request):
    login(api_client, approved_worker)
    response = api_client.post(reverse("request-apply", kwargs={"request_id": pending_request.id}))
    assert response.status_code == 409
    assert response.data == {"message": "This request is not open for applications yet."}


def test_owner_sees_the_moderation_status(api_client, client_auth, pending_request):
    login(api_client, client_auth)
    response = api_client.get(detail_url(pending_request.id))
    assert response.status_code == 200
    assert response.data["moderation_status"] == "pending"
    assert response.data["rejection_reason"] == ""


# ---- staff: the queue ----
def test_staff_queue_lists_pending_requests(api_client, staff_auth, pending_request):
    login(api_client, staff_auth)
    response = api_client.get(reverse("staff-requests"))
    assert response.status_code == 200
    assert [item["id"] for item in response.data] == [pending_request.id]


def test_staff_queue_never_shows_a_position_or_the_client(api_client, staff_auth, pending_request):
    login(api_client, staff_auth)
    item = api_client.get(reverse("staff-requests")).data[0]
    assert set(item) == {
        "id",
        "trade_id",
        "description",
        "general_area",
        "photos",
        "moderation_status",
        "rejection_reason",
        "reviewed_at",
        "created_at",
        "updated_at",
    }


def test_staff_queue_filters_by_status(api_client, staff_auth, pending_request):
    login(api_client, staff_auth)
    assert api_client.get(reverse("staff-requests"), {"status": "approved"}).data == []
    assert api_client.get(reverse("staff-requests"), {"status": "wrong"}).status_code == 400


@pytest.mark.parametrize("role", ["client", "worker"])
def test_only_staff_can_use_the_staff_endpoints(
    api_client, client_auth, approved_worker, pending_request, role
):
    login(api_client, client_auth if role == "client" else approved_worker)
    assert api_client.get(reverse("staff-requests")).status_code == 403
    approve_url = staff_url("staff-request-approve", pending_request.id)
    reject_url = staff_url("staff-request-reject", pending_request.id)
    assert api_client.post(approve_url).status_code == 403
    assert api_client.post(reject_url, {"rejection_reason": "x"}, format="json").status_code == 403
    pending_request.refresh_from_db()
    assert pending_request.moderation_status == PENDING


def test_staff_endpoints_need_a_token(api_client, pending_request):
    assert api_client.get(reverse("staff-requests")).status_code == 401


# ---- staff: approve ----
def test_staff_approve(api_client, staff_auth, pending_request):
    login(api_client, staff_auth)
    response = api_client.post(staff_url("staff-request-approve", pending_request.id))
    assert response.status_code == 200, response.data
    assert response.data["moderation_status"] == "approved"
    pending_request.refresh_from_db()
    assert pending_request.reviewed_by_user_id == staff_auth.user.id
    assert pending_request.reviewed_at is not None


def test_approved_request_reaches_the_workers(
    api_client, staff_auth, approved_worker, pending_request
):
    login(api_client, staff_auth)
    api_client.post(staff_url("staff-request-approve", pending_request.id))
    login(api_client, approved_worker)
    nearby = api_client.get(reverse("request-nearby"))
    assert pending_request.id in [item["id"] for item in nearby.data["results"]]
    assert api_client.get(detail_url(pending_request.id)).status_code == 200
    apply_url = reverse("request-apply", kwargs={"request_id": pending_request.id})
    assert api_client.post(apply_url).status_code == 201


def test_approve_twice_gives_409(api_client, staff_auth, pending_request):
    login(api_client, staff_auth)
    url = staff_url("staff-request-approve", pending_request.id)
    assert api_client.post(url).status_code == 200
    response = api_client.post(url)
    assert response.status_code == 409
    assert response.data == {"message": "Only pending requests can be reviewed."}


def test_approve_unknown_request_gives_404(api_client, staff_auth):
    login(api_client, staff_auth)
    assert api_client.post(staff_url("staff-request-approve", 999_999)).status_code == 404


# ---- staff: reject ----
def test_staff_reject_with_a_reason(api_client, staff_auth, client_auth, pending_request):
    login(api_client, staff_auth)
    url = staff_url("staff-request-reject", pending_request.id)
    response = api_client.post(url, {"rejection_reason": "  Add the problem.  "}, format="json")
    assert response.status_code == 200, response.data
    assert response.data["moderation_status"] == "rejected"
    assert response.data["rejection_reason"] == "Add the problem."  # trimmed
    login(api_client, client_auth)
    seen = api_client.get(detail_url(pending_request.id))
    assert seen.data["moderation_status"] == "rejected"
    assert seen.data["rejection_reason"] == "Add the problem."


@pytest.mark.parametrize("body", [{}, {"rejection_reason": ""}, {"rejection_reason": "   "}])
def test_reject_without_a_reason_gives_400(api_client, staff_auth, pending_request, body):
    login(api_client, staff_auth)
    url = staff_url("staff-request-reject", pending_request.id)
    assert api_client.post(url, body, format="json").status_code == 400
    pending_request.refresh_from_db()
    assert pending_request.moderation_status == PENDING


def test_reject_an_approved_request_gives_409(api_client, staff_auth, pending_request):
    login(api_client, staff_auth)
    api_client.post(staff_url("staff-request-approve", pending_request.id))
    response = api_client.post(
        staff_url("staff-request-reject", pending_request.id),
        {"rejection_reason": "Too late."},
        format="json",
    )
    assert response.status_code == 409


def test_rejected_request_stays_hidden_from_workers(
    api_client, staff_auth, approved_worker, pending_request
):
    login(api_client, staff_auth)
    api_client.post(
        staff_url("staff-request-reject", pending_request.id),
        {"rejection_reason": "Unclear."},
        format="json",
    )
    login(api_client, approved_worker)
    assert api_client.get(detail_url(pending_request.id)).status_code == 403


def test_decided_requests_are_listed_by_status(api_client, staff_auth, pending_request):
    login(api_client, staff_auth)
    api_client.post(
        staff_url("staff-request-reject", pending_request.id),
        {"rejection_reason": "Unclear."},
        format="json",
    )
    assert api_client.get(reverse("staff-requests")).data == []
    rejected = api_client.get(reverse("staff-requests"), {"status": "rejected"}).data
    assert [item["id"] for item in rejected] == [pending_request.id]


# ---- the owner edits a pending or rejected request ----
def test_owner_edits_a_pending_request(api_client, client_auth, pending_request, request_data):
    login(api_client, client_auth)
    response = api_client.patch(
        detail_url(pending_request.id), edit_data(request_data), format="json"
    )
    assert response.status_code == 200, response.data
    assert response.data["description"] == "The tap leaks under the sink."
    assert response.data["moderation_status"] == "pending"


def test_editing_a_rejected_request_sends_it_back_to_pending(
    api_client, staff_auth, client_auth, pending_request, request_data
):
    login(api_client, staff_auth)
    api_client.post(
        staff_url("staff-request-reject", pending_request.id),
        {"rejection_reason": "Unclear."},
        format="json",
    )
    login(api_client, client_auth)
    response = api_client.patch(
        detail_url(pending_request.id), edit_data(request_data), format="json"
    )
    assert response.status_code == 200, response.data
    assert response.data["moderation_status"] == "pending"
    assert response.data["rejection_reason"] == ""
    assert response.data["reviewed_at"] is None
    login(api_client, staff_auth)  # it is back in the queue
    assert [i["id"] for i in api_client.get(reverse("staff-requests")).data] == [pending_request.id]


def test_approved_request_cannot_be_edited(
    api_client, staff_auth, client_auth, pending_request, request_data
):
    login(api_client, staff_auth)
    api_client.post(staff_url("staff-request-approve", pending_request.id))
    login(api_client, client_auth)
    response = api_client.patch(
        detail_url(pending_request.id), edit_data(request_data), format="json"
    )
    assert response.status_code == 409
    assert response.data == {"message": "Only a pending or rejected request can be changed."}
    pending_request.refresh_from_db()
    assert pending_request.description == request_data["description"]


def test_only_the_owner_can_edit(api_client, other_client_auth, pending_request, request_data):
    login(api_client, other_client_auth)
    response = api_client.patch(
        detail_url(pending_request.id), edit_data(request_data), format="json"
    )
    assert response.status_code == 403
    pending_request.refresh_from_db()
    assert pending_request.description == request_data["description"]


def test_a_worker_cannot_edit(api_client, approved_worker, pending_request, request_data):
    login(api_client, approved_worker)
    response = api_client.patch(
        detail_url(pending_request.id), edit_data(request_data), format="json"
    )
    assert response.status_code == 403


def test_edit_unknown_trade_gives_404(api_client, client_auth, pending_request, request_data):
    login(api_client, client_auth)
    response = api_client.patch(
        detail_url(pending_request.id), edit_data(request_data, trade_id=999_999), format="json"
    )
    assert response.status_code == 404


# ---- editing the photos ----
def test_edit_keeps_removes_and_adds_photos(client_auth, request_data):
    job_request = services.create_request(
        client_user_id=client_auth.user.id,
        photos=[make_image("a.png"), make_image("b.png")],
        **request_data,
    )
    first, second = list(job_request.photos.order_by("id"))
    updated = services.update_request(
        request_id=job_request.id,
        client_user_id=client_auth.user.id,
        keep_photo_ids=[first.id],
        photos=[make_image("c.png")],
        **{**request_data, "latitude": job_request.latitude, "longitude": job_request.longitude},
    )
    ids = list(updated.photos.values_list("id", flat=True))
    assert first.id in ids and second.id not in ids and len(ids) == 2


def test_edit_cannot_keep_a_photo_of_another_request(client_auth, other_client_auth, request_data):
    other = services.create_request(
        client_user_id=other_client_auth.user.id, photos=[make_image("x.png")], **request_data
    )
    mine = services.create_request(client_user_id=client_auth.user.id, **request_data)
    with pytest.raises(ApplicationError):
        services.update_request(
            request_id=mine.id,
            client_user_id=client_auth.user.id,
            keep_photo_ids=[other.photos.get().id],
            **request_data,
        )


def test_edit_with_more_than_three_photos_gives_400(client_auth, request_data):
    job_request = services.create_request(
        client_user_id=client_auth.user.id,
        photos=[make_image(f"{n}.png") for n in range(3)],
        **request_data,
    )
    keep = list(job_request.photos.values_list("id", flat=True))
    with pytest.raises(ApplicationError):
        services.update_request(
            request_id=job_request.id,
            client_user_id=client_auth.user.id,
            keep_photo_ids=keep,
            photos=[make_image("extra.png")],
            **request_data,
        )


def test_a_bad_photo_in_an_edit_changes_nothing(client_auth, request_data):
    job_request = services.create_request(
        client_user_id=client_auth.user.id, photos=[make_image("a.png")], **request_data
    )
    old = job_request.photos.get()
    bad = make_image("bad.png")
    bad.file.seek(0)
    broken = type(bad)("bad.png", b"not an image", content_type="image/png")
    with pytest.raises(ApplicationError):
        services.update_request(
            request_id=job_request.id,
            client_user_id=client_auth.user.id,
            keep_photo_ids=[],
            photos=[broken],
            **request_data,
        )
    assert job_request.photos.get().id == old.id  # the old photo is still there


# ---- services: the staff check does not rely on the API ----
# The roles come from the token, as the API passes them (M1.3): no call to accounts.
def test_a_non_staff_user_cannot_approve_in_the_service(client_auth, pending_request):
    with pytest.raises(Forbidden):
        services.approve_request(
            request_id=pending_request.id, staff_user_id=client_auth.user.id, roles=["client"]
        )
    with pytest.raises(Forbidden):
        services.reject_request(
            request_id=pending_request.id,
            staff_user_id=client_auth.user.id,
            rejection_reason="x",
            roles=["client"],
        )


def test_reviewing_a_decided_request_in_the_service_gives_conflict(staff_auth, pending_request):
    services.approve_request(
        request_id=pending_request.id, staff_user_id=staff_auth.user.id, roles=["staff"]
    )
    with pytest.raises(Conflict):
        services.approve_request(
            request_id=pending_request.id, staff_user_id=staff_auth.user.id, roles=["staff"]
        )


def test_staff_roles_come_from_the_caller_not_from_the_database(client_auth, pending_request):
    """The service trusts the roles it is given (from the verified token), like workers (M1.2)."""
    job_request = services.approve_request(
        request_id=pending_request.id, staff_user_id=client_auth.user.id, roles=["staff"]
    )
    assert job_request.moderation_status == "approved"
