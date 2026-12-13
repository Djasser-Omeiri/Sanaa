"""M3.8: DELETE /api/v1/requests/{id}: the client deletes their own request while nobody has
applied to it. The photos go with it, and their files once the deletion is saved."""

from pathlib import Path

import pytest
from django.urls import reverse
from sanaa_common.exceptions import Conflict, NotFound

from apps.jobs import services
from apps.jobs.models import JobRequest, RequestPhoto
from apps.jobs.tests.factories import approve, make_image

pytestmark = pytest.mark.django_db


def url(request_id: int) -> str:
    return reverse("request-detail", kwargs={"request_id": request_id})


def as_user(api_client, auth):
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {auth.access}")
    return api_client


@pytest.fixture
def pending_request(client_auth, request_data):
    """Waiting for the staff, with 2 photos."""
    return services.create_request(
        client_user_id=client_auth.user.id,
        photos=[make_image("a.png"), make_image("b.png")],
        **request_data,
    )


def stored_files(job_request) -> list[Path]:
    return [Path(photo.image.path) for photo in job_request.photos.all()]


# ---- what the owner can delete ----
def test_the_owner_deletes_a_request_waiting_for_approval_with_its_photos(
    api_client, client_auth, pending_request, django_capture_on_commit_callbacks
):
    files = stored_files(pending_request)
    assert len(files) == 2 and all(f.exists() for f in files)

    with django_capture_on_commit_callbacks(execute=True):
        response = as_user(api_client, client_auth).delete(url(pending_request.id))

    assert response.status_code == 204
    assert response.content == b""  # no body
    assert not JobRequest.objects.filter(id=pending_request.id).exists()
    assert not RequestPhoto.objects.filter(request_id=pending_request.id).exists()
    assert not any(f.exists() for f in files)  # the files left the jobs-media volume
    gone = as_user(api_client, client_auth).get(url(pending_request.id))
    assert gone.status_code == 404


def test_the_owner_deletes_an_open_request_with_no_application(
    api_client, client_auth, open_request
):
    response = as_user(api_client, client_auth).delete(url(open_request.id))
    assert response.status_code == 204
    assert not JobRequest.objects.filter(id=open_request.id).exists()


def test_a_rejected_request_can_be_deleted(api_client, client_auth, pending_request):
    pending_request.moderation_status = JobRequest.ModerationStatus.REJECTED
    pending_request.rejection_reason = "Please add a photo."
    pending_request.save()
    assert as_user(api_client, client_auth).delete(url(pending_request.id)).status_code == 204


# ---- what is refused ----
def test_a_request_with_an_application_gives_409(
    api_client, client_auth, open_request, approved_worker
):
    services.apply_to_request(request_id=open_request.id, worker_user_id=approved_worker.user.id)
    response = as_user(api_client, client_auth).delete(url(open_request.id))
    assert response.status_code == 409
    assert "message" in response.data
    assert JobRequest.objects.filter(id=open_request.id).exists()


def test_a_request_with_a_confirmed_worker_gives_409(
    api_client, client_auth, open_request, approved_worker
):
    application = services.apply_to_request(
        request_id=open_request.id, worker_user_id=approved_worker.user.id
    )
    services.confirm_worker(
        request_id=open_request.id,
        application_id=application.id,
        client_user_id=client_auth.user.id,
    )
    assert as_user(api_client, client_auth).delete(url(open_request.id)).status_code == 409
    assert JobRequest.objects.filter(id=open_request.id).exists()


def test_another_clients_request_gives_404(api_client, other_client_auth, open_request):
    """404, not 403: another client does not even learn that the request exists."""
    response = as_user(api_client, other_client_auth).delete(url(open_request.id))
    assert response.status_code == 404
    assert JobRequest.objects.filter(id=open_request.id).exists()


def test_an_unknown_request_gives_404(api_client, client_auth):
    assert as_user(api_client, client_auth).delete(url(999_999)).status_code == 404


def test_a_worker_gets_403(api_client, worker_auth, open_request):
    assert as_user(api_client, worker_auth).delete(url(open_request.id)).status_code == 403
    assert JobRequest.objects.filter(id=open_request.id).exists()


def test_no_token_gives_401(api_client, open_request):
    assert api_client.delete(url(open_request.id)).status_code == 401
    assert JobRequest.objects.filter(id=open_request.id).exists()


# ---- the service itself ----
def test_a_refused_deletion_keeps_the_photo_files(
    client_auth, approved_worker, request_data, django_capture_on_commit_callbacks
):
    job_request = approve(
        services.create_request(
            client_user_id=client_auth.user.id, photos=[make_image("a.png")], **request_data
        )
    )
    services.apply_to_request(request_id=job_request.id, worker_user_id=approved_worker.user.id)
    files = stored_files(job_request)
    with django_capture_on_commit_callbacks(execute=True):
        with pytest.raises(Conflict):
            services.delete_request(request_id=job_request.id, client_user_id=client_auth.user.id)
    assert all(f.exists() for f in files)


def test_deleting_twice_gives_404_the_second_time(client_auth, open_request):
    services.delete_request(request_id=open_request.id, client_user_id=client_auth.user.id)
    with pytest.raises(NotFound):
        services.delete_request(request_id=open_request.id, client_user_id=client_auth.user.id)


def test_deleting_publishes_no_event(
    client_auth, open_request, published, django_capture_on_commit_callbacks
):
    """Nobody applied, so nobody needs to be told (no new event in section 5)."""
    with django_capture_on_commit_callbacks(execute=True):
        services.delete_request(request_id=open_request.id, client_user_id=client_auth.user.id)
    assert published == []


def test_the_endpoint_is_in_swagger(api_client, client_auth):
    schema = as_user(api_client, client_auth).get("/api/schema/?format=json").json()
    operation = schema["paths"]["/api/v1/requests/{request_id}"]["delete"]
    assert "204" in operation["responses"]
