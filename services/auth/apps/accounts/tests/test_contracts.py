"""M3.5, provider side: the real GET /internal/users answers what its contract says.

Jobs (get_users, get_user) and workers (get_user_names) read this answer; their consumer
tests use the examples of the same schema (libs/sanaa_common/sanaa_common/contracts/).
"""

import pytest
from sanaa_common import contracts

from apps.accounts.models import User

pytestmark = pytest.mark.django_db
TOKEN = "test-internal-token"


@pytest.fixture(autouse=True)
def internal_token(settings):
    settings.INTERNAL_SERVICE_TOKEN = TOKEN


def test_internal_users_follows_its_contract(api_client):
    with_phone = User.objects.create_user(
        full_name="Amine Benali", phone="0555123456", password="x"
    )
    email_only = User.objects.create_user(full_name="Sara Haddad", email="s@mail.com", password="x")
    response = api_client.get(
        "/internal/users",
        {"ids": f"{with_phone.id},{email_only.id},999999"},
        HTTP_X_SERVICE_TOKEN=TOKEN,
    )
    assert response.status_code == 200
    contracts.validate("users", response.json())
    assert len(response.json()) == 2  # the unknown id is left out
    assert {row["phone"] for row in response.json()} == {"0555123456", None}


def test_an_empty_answer_follows_the_contract_too(api_client):
    response = api_client.get("/internal/users", {"ids": "999999"}, HTTP_X_SERVICE_TOKEN=TOKEN)
    contracts.validate("users", response.json())
