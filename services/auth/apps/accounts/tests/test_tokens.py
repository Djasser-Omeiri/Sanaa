"""RS256 tokens (M3.1): auth signs, any service verifies with the public key alone."""

import hashlib
import hmac
import json
from datetime import timedelta

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from django.urls import reverse
from jwt.utils import base64url_encode
from sanaa_common.testing import TEST_PUBLIC_KEY, make_token

PASSWORD = "Str0ng-Pass-2026"

pytestmark = pytest.mark.django_db


def register_and_login(api_client, *, role="worker"):
    api_client.post(
        reverse("auth-register"),
        {"full_name": "Karim Mansouri", "phone": "0555100011", "password": PASSWORD, "role": role},
        format="json",
    )
    r = api_client.post(
        reverse("auth-login"), {"identifier": "0555100011", "password": PASSWORD}, format="json"
    )
    assert r.status_code == 200, r.data
    return r.data


def me(api_client, token):
    return api_client.get(reverse("me"), HTTP_AUTHORIZATION=f"Bearer {token}")


def test_the_token_header_says_rs256(api_client):
    tokens = register_and_login(api_client)
    assert jwt.get_unverified_header(tokens["access"])["alg"] == "RS256"
    assert jwt.get_unverified_header(tokens["refresh"])["alg"] == "RS256"


def test_the_token_carries_user_id_and_roles(api_client):
    tokens = register_and_login(api_client, role="worker")
    claims = jwt.decode(tokens["access"], options={"verify_signature": False})
    # SimpleJWT writes the id as text; sanaa_common.authentication.TokenUser makes it a number
    # again in the services that only verify tokens.
    assert claims["user_id"].isdigit()
    assert claims["roles"] == ["worker"]
    assert claims["exp"] - claims["iat"] == 30 * 60  # the 30 minute access token


def test_the_public_key_alone_verifies_the_token(api_client):
    """What another service does: no database, no call to auth, only the public key."""
    tokens = register_and_login(api_client)
    claims = jwt.decode(tokens["access"], TEST_PUBLIC_KEY, algorithms=["RS256"])
    assert claims["token_type"] == "access"


def test_a_refreshed_access_token_keeps_the_roles(api_client):
    tokens = register_and_login(api_client, role="client")
    r = api_client.post(reverse("auth-refresh"), {"refresh": tokens["refresh"]}, format="json")
    claims = jwt.decode(r.data["access"], TEST_PUBLIC_KEY, algorithms=["RS256"])
    assert claims["roles"] == ["client"]


def test_a_good_token_opens_me(api_client):
    tokens = register_and_login(api_client)
    assert me(api_client, tokens["access"]).status_code == 200


def test_a_tampered_token_is_refused(api_client):
    tokens = register_and_login(api_client, role="client")
    header, payload, signature = tokens["access"].split(".")
    claims = jwt.decode(tokens["access"], options={"verify_signature": False})
    claims["roles"] = ["staff"]  # try to become staff without the private key
    # only the middle part is used: the token keeps auth's header and old signature
    forged_payload = base64url_encode(json.dumps(claims).encode()).decode()
    tampered = f"{header}.{forged_payload}.{signature}"
    assert me(api_client, tampered).status_code == 401


def test_an_expired_token_is_refused(api_client):
    register_and_login(api_client)
    expired = make_token(1, ["worker"], lifetime=timedelta(seconds=-1))
    assert me(api_client, expired).status_code == 401


def test_a_token_signed_with_another_key_is_refused(api_client):
    tokens = register_and_login(api_client)
    claims = jwt.decode(tokens["access"], options={"verify_signature": False})
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    forged = jwt.encode(claims, other_key, algorithm="RS256")
    assert me(api_client, forged).status_code == 401


def test_an_hs256_token_made_with_the_public_key_is_refused(api_client):
    """The classic RS256 attack: sign with HS256, using the public key as the secret."""
    tokens = register_and_login(api_client)
    claims = jwt.decode(tokens["access"], options={"verify_signature": False})
    header = base64url_encode(b'{"alg":"HS256","typ":"JWT"}').decode()
    payload = base64url_encode(json.dumps(claims).encode()).decode()
    signature = hmac.new(TEST_PUBLIC_KEY.encode(), f"{header}.{payload}".encode(), hashlib.sha256)
    forged = f"{header}.{payload}.{base64url_encode(signature.digest()).decode()}"
    assert me(api_client, forged).status_code == 401
