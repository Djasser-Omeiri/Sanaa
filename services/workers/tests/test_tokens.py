"""M3.2: workers accepts the auth service's tokens alone, with the public key.

No users table, no call to auth to check a token: JWTStatelessUserAuthentication builds the
user from the token, and sanaa_common.authentication.TokenUser gives its id back as a number.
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

from apps.workers.models import Trade, WorkerProfile

pytestmark = pytest.mark.django_db


def bearer(token):
    return {"HTTP_AUTHORIZATION": f"Bearer {token}"}


def test_there_is_no_users_table_here():
    tables = connection.introspection.table_names()
    assert not any(table.startswith(("accounts_", "jobs_", "reviews_")) for table in tables)
    assert "workers_workerprofile" in tables


def test_a_new_database_has_the_trades():
    """Step 2: the data migration of GP task B1.2 fills the trades of a new workers-db."""
    names = set(Trade.objects.values_list("name", flat=True))
    assert names == {"Carpenter", "Electrician", "Mason", "Painter", "Plumber"}


def test_a_token_of_auth_is_accepted_without_calling_auth(api_client, fake_auth):
    r = api_client.get("/api/v1/trades", **bearer(make_token(7, ["client"])))
    assert r.status_code == 200
    assert fake_auth.calls == []  # the token was checked here, with the public key only


def test_the_owner_of_a_profile_is_recognised_from_the_token(api_client):
    """Auth writes the id as text ("7"); TokenUser must give 7, so the profile is stored for
    user 7 and found again with the next token."""
    claims = jwt.decode(make_token(7, ["worker"]), options={"verify_signature": False})
    assert claims["user_id"] == "7"
    created = api_client.post(
        "/api/v1/workers/me/profile",
        {
            "bio": "Pipes.",
            "base_latitude": "36.753800",
            "base_longitude": "3.058900",
            "search_radius_km": 15,
            "trade_ids": [Trade.objects.get(name="Plumber").id],
        },
        format="json",
        **bearer(make_token(7, ["worker"])),
    )
    assert created.status_code == 201, created.data
    assert WorkerProfile.objects.get().user_id == 7
    mine = api_client.get("/api/v1/workers/me/profile", **bearer(make_token(7, ["worker"])))
    assert mine.status_code == 200
    assert mine.data["id"] == created.data["id"]


def test_the_roles_of_the_token_decide(api_client):
    staff = api_client.get("/api/v1/staff/posts", **bearer(make_token(1, ["staff"])))
    client = api_client.get("/api/v1/staff/posts", **bearer(make_token(1, ["client"])))
    assert staff.status_code == 200
    assert client.status_code == 403


def test_no_token_is_refused(api_client):
    assert api_client.get("/api/v1/trades").status_code == 401


def test_an_expired_token_is_refused(api_client):
    token = make_token(7, ["client"], lifetime=timedelta(seconds=-1))
    assert api_client.get("/api/v1/trades", **bearer(token)).status_code == 401


def test_a_tampered_token_is_refused(api_client):
    header, _, signature = make_token(7, ["client"]).split(".")
    claims = jwt.decode(make_token(7, ["client"]), options={"verify_signature": False})
    claims["roles"] = ["staff"]
    payload = jwt.encode(claims, TEST_PRIVATE_KEY, algorithm="RS256").split(".")[1]
    tampered = f"{header}.{payload}.{signature}"  # new payload, old signature
    assert api_client.get("/api/v1/staff/posts", **bearer(tampered)).status_code == 401


def test_a_token_signed_with_another_key_is_refused(api_client):
    claims = jwt.decode(make_token(7, ["staff"]), options={"verify_signature": False})
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    forged = jwt.encode(claims, other, algorithm="RS256")
    assert api_client.get("/api/v1/trades", **bearer(forged)).status_code == 401


def test_an_hs256_token_made_with_the_public_key_is_refused(api_client):
    """The classic RS256 attack (M7.1): sign with HS256, using the public key as the secret."""
    claims = jwt.decode(make_token(7, ["staff"]), options={"verify_signature": False})
    header = base64url_encode(b'{"alg":"HS256","typ":"JWT"}').decode()
    payload = base64url_encode(json.dumps(claims).encode()).decode()
    signature = hmac.new(TEST_PUBLIC_KEY.encode(), f"{header}.{payload}".encode(), hashlib.sha256)
    forged = f"{header}.{payload}.{base64url_encode(signature.digest()).decode()}"
    assert api_client.get("/api/v1/trades", **bearer(forged)).status_code == 401
