"""The account part of the A3.2 privacy tests, moved here with accounts in M3.1 (FC2)."""

import pytest
from rest_framework.test import APIClient

PASSWORD = "Str0ng-Pass-2026"

pytestmark = pytest.mark.django_db


def register(client, *, phone, role="client", name="Amine Benali"):
    return client.post(
        "/api/v1/auth/register",
        {"full_name": name, "phone": phone, "password": PASSWORD, "role": role},
        format="json",
    )


def test_anonymous_users_can_only_register_and_log_in():
    client = APIClient()
    assert register(client, phone="0555100001").status_code == 201
    login = client.post(
        "/api/v1/auth/login", {"identifier": "0555100001", "password": PASSWORD}, format="json"
    )
    assert login.status_code == 200
    assert client.get("/api/v1/me").status_code == 401
    assert client.patch("/api/v1/me", {"full_name": "X"}, format="json").status_code == 401


def test_me_shows_only_the_connected_user():
    client = APIClient()
    register(client, phone="0555100001", name="Amine Benali")
    other = register(APIClient(), phone="0555100002", name="Lydia Hamidi")
    access = other.data["access"]
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    text = client.get("/api/v1/me").content.decode()
    assert "0555100002" in text and "Lydia" in text
    assert "0555100001" not in text and "Amine" not in text


def test_the_user_list_with_phones_is_for_other_services_only():
    """GET /internal/users gives phones (FP8 needs them), so a person can never call it."""
    client = APIClient()
    token = register(client, phone="0555100001").data["access"]
    assert client.get("/internal/users?ids=1").status_code == 403
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert client.get("/internal/users?ids=1").status_code == 403
