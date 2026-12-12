import pytest
from django.urls import reverse

from apps.accounts.models import User
from apps.accounts.services import issue_tokens

TOKEN = "test-internal-token"
URL = "/internal/users"

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def internal_token(settings):
    settings.INTERNAL_SERVICE_TOKEN = TOKEN


@pytest.fixture
def users():
    return [
        User.objects.create_user(full_name="Amine Benali", phone="0555123456", password="x"),
        User.objects.create_user(full_name="Sara Haddad", email="sara@mail.com", password="x"),
        User.objects.create_user(full_name="Other Person", phone="0666123456", password="x"),
    ]


def test_route_is_outside_api_v1():
    assert reverse("internal-users") == URL


def test_no_header_is_refused(api_client, users):
    r = api_client.get(URL, {"ids": users[0].id})
    assert r.status_code == 403


def test_wrong_token_is_refused(api_client, users):
    r = api_client.get(URL, {"ids": users[0].id}, HTTP_X_SERVICE_TOKEN="wrong")
    assert r.status_code == 403


def test_user_token_is_refused(api_client, users):
    access, _ = issue_tokens(user=users[0])
    r = api_client.get(URL, {"ids": users[0].id}, HTTP_AUTHORIZATION=f"Bearer {access}")
    assert r.status_code == 403


def test_empty_setting_refuses_even_an_empty_header(api_client, users, settings):
    settings.INTERNAL_SERVICE_TOKEN = ""
    r = api_client.get(URL, {"ids": users[0].id}, HTTP_X_SERVICE_TOKEN="")
    assert r.status_code == 403


def test_right_token_returns_the_users(api_client, users):
    amine, sara, _ = users
    ids = f"{sara.id},{amine.id},999999"  # unknown ids are left out
    r = api_client.get(URL, {"ids": ids}, HTTP_X_SERVICE_TOKEN=TOKEN)
    assert r.status_code == 200
    assert r.json() == [
        {"id": amine.id, "full_name": "Amine Benali", "phone": "0555123456"},
        {"id": sara.id, "full_name": "Sara Haddad", "phone": None},
    ]


def test_no_ids_gives_an_empty_list(api_client, users):
    r = api_client.get(URL, HTTP_X_SERVICE_TOKEN=TOKEN)
    assert r.status_code == 200
    assert r.json() == []


@pytest.mark.parametrize("ids", ["1,abc", "0", "-5", "99999999999999999999"])
def test_bad_ids_give_400(api_client, ids):
    r = api_client.get(URL, {"ids": ids}, HTTP_X_SERVICE_TOKEN=TOKEN)
    assert r.status_code == 400
    assert "message" in r.json()


def test_internal_views_are_not_in_the_public_schema(api_client):
    r = api_client.get("/api/schema/", {"format": "json"})
    assert r.status_code == 200
    paths = r.json()["paths"]
    assert not any(p.startswith("/internal/") for p in paths)
    assert "/health" not in paths
