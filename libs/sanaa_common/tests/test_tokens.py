"""make_token is accepted by the verifier the services use, and the key file helpers."""

from datetime import timedelta

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.core.exceptions import ImproperlyConfigured

from sanaa_common.jwt_keys import signing_key_from_file, verifying_key_from_file
from sanaa_common.testing import TEST_PRIVATE_KEY, TEST_PUBLIC_KEY, auth_header, make_token


def test_make_token_is_accepted_without_a_users_table(api_client):
    r = api_client.get("/whoami", **auth_header(7, ["worker", "client"]))
    assert r.status_code == 200
    assert r.json() == {"user_id": 7, "roles": ["worker", "client"]}


def test_the_id_is_text_in_the_token_and_a_number_in_the_service(api_client):
    """SimpleJWT writes "7"; the services compare with numbers, so TokenUser converts it."""
    claims = jwt.decode(make_token(7, ["worker"]), TEST_PUBLIC_KEY, algorithms=["RS256"])
    assert claims["user_id"] == "7"
    assert api_client.get("/whoami", **auth_header(7, ["worker"])).json()["user_id"] == 7


def test_a_token_without_a_valid_user_id_is_refused(api_client):
    claims = jwt.decode(make_token(7, ["worker"]), TEST_PUBLIC_KEY, algorithms=["RS256"])
    claims["user_id"] = "not-a-number"
    token = jwt.encode(claims, TEST_PRIVATE_KEY, algorithm="RS256")
    assert api_client.get("/whoami", HTTP_AUTHORIZATION=f"Bearer {token}").status_code == 401


def test_the_roles_reach_the_permissions(api_client):
    assert api_client.get("/worker-only", **auth_header(7, ["worker"])).status_code == 200
    assert api_client.get("/worker-only", **auth_header(7, ["client"])).status_code == 403


def test_no_token_is_401(api_client):
    assert api_client.get("/whoami").status_code == 401


def test_an_expired_token_is_refused(api_client):
    token = make_token(7, ["worker"], lifetime=timedelta(seconds=-1))
    assert api_client.get("/whoami", HTTP_AUTHORIZATION=f"Bearer {token}").status_code == 401


def test_a_token_signed_with_another_key_is_refused(api_client):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    claims = jwt.decode(make_token(7, ["staff"]), TEST_PUBLIC_KEY, algorithms=["RS256"])
    forged = jwt.encode(claims, other, algorithm="RS256")
    assert api_client.get("/whoami", HTTP_AUTHORIZATION=f"Bearer {forged}").status_code == 401


def test_key_files_are_read(tmp_path):
    public = tmp_path / "jwt_public.pem"
    private = tmp_path / "jwt_private.pem"
    public.write_text(TEST_PUBLIC_KEY)
    private.write_text(TEST_PRIVATE_KEY)
    assert verifying_key_from_file(public) == TEST_PUBLIC_KEY
    assert signing_key_from_file(str(private)) == TEST_PRIVATE_KEY


def test_key_file_errors_are_clear(tmp_path):
    with pytest.raises(ImproperlyConfigured, match="not set"):
        verifying_key_from_file(None)
    with pytest.raises(ImproperlyConfigured, match="cannot read"):
        verifying_key_from_file(tmp_path / "missing.pem")
    wrong = tmp_path / "wrong.pem"
    wrong.write_text(TEST_PRIVATE_KEY)  # a private key where the public one is expected
    with pytest.raises(ImproperlyConfigured, match="public key"):
        verifying_key_from_file(wrong)


def test_the_test_keys_are_a_matching_pair():
    private = serialization.load_pem_private_key(TEST_PRIVATE_KEY.encode(), password=None)
    public_pem = private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    assert public_pem.decode().strip() == TEST_PUBLIC_KEY.strip()
