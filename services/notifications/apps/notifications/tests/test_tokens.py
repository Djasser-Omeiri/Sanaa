"""M7.1: notifications accepts the auth service's tokens alone, with the public key.

The same checks as the test_tokens.py of auth, workers and jobs: no users table, no call to
auth, the user of the token decides whose notifications are shown, and a missing, expired,
tampered, other-key or HS256 token is refused.
"""

import hashlib
import hmac
import json
from datetime import timedelta

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from django.db import connection
from jwt.utils import base64url_encode
from sanaa_common.testing import TEST_PRIVATE_KEY, TEST_PUBLIC_KEY, make_token

from apps.notifications.models import Notification

pytestmark = pytest.mark.django_db

URL = "/api/v1/notifications"


def bearer(token):
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


def test_there_is_no_users_table_here():
    # The users live in auth (accounts_*). Django's own auth tables exist but stay empty: they
    # are only there for DRF's permissions, as in workers and jobs.
    tables = connection.introspection.table_names()
    assert not any(table.startswith(("accounts_", "jobs_", "workers_")) for table in tables)
    assert "notifications_notification" in tables


def test_a_token_of_auth_is_accepted_without_calling_auth(api_client):
    # No fake auth and no network: the public key alone verifies the token.
    assert api_client.get(URL, **bearer(make_token(7, ["client"]))).status_code == 200


def test_the_user_of_the_token_decides_whose_notifications_are_shown(api_client):
    Notification.objects.create(user_id=7, kind="application.created", data={"request_id": 1})

    mine = api_client.get(URL, **bearer(make_token(7, ["client"])))
    other = api_client.get(URL, **bearer(make_token(8, ["client"])))

    # The id of the token is text in the JWT; TokenUser gives it back as the stored number.
    assert mine.status_code == 200 and mine.data["count"] == 1
    assert other.status_code == 200 and other.data["count"] == 0


def test_no_token_is_refused(api_client):
    assert api_client.get(URL).status_code == 401


def test_an_expired_token_is_refused(api_client):
    token = make_token(7, ["client"], lifetime=timedelta(seconds=-1))
    assert api_client.get(URL, **bearer(token)).status_code == 401


def test_a_tampered_token_is_refused(api_client):
    header, _, signature = make_token(7, ["client"]).split(".")
    claims = jwt.decode(make_token(7, ["client"]), options={"verify_signature": False})
    claims["user_id"] = "8"  # read the notifications of someone else
    payload = jwt.encode(claims, TEST_PRIVATE_KEY, algorithm="RS256").split(".")[1]
    tampered = f"{header}.{payload}.{signature}"  # new payload, old signature
    assert api_client.get(URL, **bearer(tampered)).status_code == 401


def test_a_token_signed_with_another_key_is_refused(api_client):
    claims = jwt.decode(make_token(7, ["client"]), options={"verify_signature": False})
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    forged = jwt.encode(claims, other, algorithm="RS256")
    assert api_client.get(URL, **bearer(forged)).status_code == 401


def test_an_hs256_token_made_with_the_public_key_is_refused(api_client):
    """The classic RS256 attack: sign with HS256, using the public key as the secret."""
    claims = jwt.decode(make_token(7, ["client"]), options={"verify_signature": False})
    header = base64url_encode(b'{"alg":"HS256","typ":"JWT"}').decode()
    payload = base64url_encode(json.dumps(claims).encode()).decode()
    signature = hmac.new(TEST_PUBLIC_KEY.encode(), f"{header}.{payload}".encode(), hashlib.sha256)
    forged = f"{header}.{payload}.{base64url_encode(signature.digest()).decode()}"
    assert api_client.get(URL, **bearer(forged)).status_code == 401
