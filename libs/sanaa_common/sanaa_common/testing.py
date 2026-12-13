"""Test helpers (M2.2): log in without an auth service.

FOR TESTS ONLY. The key pair below is public (it is in the repository), so a token signed
with it proves nothing. No real setting may ever use these keys: production keys are
generated on the auth server and never committed (section 7 step 1).

In a service's test settings:

    from sanaa_common.testing import TEST_SIMPLE_JWT
    SIMPLE_JWT = {**SIMPLE_JWT, **TEST_SIMPLE_JWT}

In a test:

    from sanaa_common.testing import auth_header
    api_client.get("/api/v1/workers/me/profile", **auth_header(7, ["worker"]))
"""

import uuid
from datetime import UTC, datetime, timedelta

import jwt

TEST_PRIVATE_KEY = """-----BEGIN PRIVATE KEY-----
MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQDfgAtUztYzg/C0
bz8c+EOQDpi2CXrxGAE0WK6ev5LhH7EB2Yyr/ro14LRUk3ItYcE+WUbdIg6ftswr
GB0MPoOPDJ9j0F0JAO+W0Gp6fqEBxzmOmFOlP0vP3ZhdaNrfmvn3aw0071Pat431
19styvuJEedT5wWelU7Oys/ij4QuApOvsHcVM8LywSZDLIaDMfU3FHfW9ttYrKf+
cdx7U26dy6FM1EF/zFz9nuKxU/N2stVrK4LAnoZLQckuscvQZWMDdvOf49mC1bG6
lr1SzH36AVVeQmPRbnyr1j9oVEjp0D7GZj4w6xpGCKtU10FBAP8U6z0i9/GVh8VA
4dUI+rafAgMBAAECggEAHi0wWnpgMC3Hrt+5CnT4JQKI2ptGaY2vgUfasT3LMRuR
pLRLlWAb+EZR/XwNqymgaTCuAWbQc/6/Flp3zD1sj0CfDLUHZWh7m5tMT88PzNOq
ESIUDnhmCLeHaPqirWpEBy9XEHyij8y/csrQTHXe/HovB68Q8oEqVirKuBu0jG7f
8bRInTVz6/F4yYiN+sVXC67YV0Tdd3Osl79t9OqoTSJF80CmCQc0REdFIfXCUdwS
0BUBKwdeZSW7YSPXah6HqxSxT3yc7viU0JoIGjRtYzcuexG4Mf5KKkU05qSba/YA
IH/a2HfIK2oHimlT9ongrUxie/KVHoVSsDwEK4zpgQKBgQD86HRiXmZqP68tXqot
qVAsqdiXXWAzpStUiX2xfyF1C1ZyHiJrvzz4PArJF3wr3Ha4d8WIGeJx6Jz9/Ki5
Kr5YmWQUzb8yqMuoOZDt37CwBeLwq7/pRkBiVEwqYiVqttV49HsqBeYq9rVKQDx8
yb6QsXGSth78mMumCd2cE2FD4QKBgQDiO4y2OJqC1yK7JO2s8Z//9CdpkMt2LnyF
rahgod/aXw9Q7ffyDlRCiUXoOn/XRlfUJ/YidZM+7/opyykN7D7bYkpeK2gqEziB
oSZsjpPhLI5dYVLhMuhRI+MPG3ie4cIfm2m3/B0fNEKIeLz91H+w5UlWjfPBNSMo
fFCH0XtKfwKBgQDgYtWv2RWAuxQPaugOLyRlHCSA12XdLHQvQvV0H9ltYSvHgBkG
A9xyWcMv+1g+ChKDRDDLujuA2ONBLYP9FYFgVmfHVWyH498dWEXP5yF6ax6YbamN
rLi/BQ+2ovGTprfr4u3LsQQvpkfeovOHu+8JrYWYp2ECuAYnQKWQLlmjwQKBgG5m
vR5XtR9QuYQ2Wz5gk8Imde1QWdoMiXv66QZvOHyqkyDdYHhhgcEOmGzhz21QyJ+h
+L2MPxUhqyUmHZzLw0jwSHZ4HFccFiE8cTHcylHCmp77VaTMYQ7nwnCm6VAvv7oI
76h3ggauTCGpOiFsx/udiRKSJ3gL5GJneC0vj0klAoGANkQRarmmTC64YK1ywZgH
o9CGarG1O1Zke7/QQlkYN1ObZQL1gc7EiSUL4Ndr+X959/uFod1r4k4WoMNYq3Ab
IFrAySd7PDYTFS+dvD4vN9F1A/1WRVvQK/ZSu2qYIM7pbhPQuY5jPUso2xaodIMu
dKjnv/E1SQhcSEU9xxylwGU=
-----END PRIVATE KEY-----
"""

TEST_PUBLIC_KEY = """-----BEGIN PUBLIC KEY-----
MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEA34ALVM7WM4PwtG8/HPhD
kA6Ytgl68RgBNFiunr+S4R+xAdmMq/66NeC0VJNyLWHBPllG3SIOn7bMKxgdDD6D
jwyfY9BdCQDvltBqen6hAcc5jphTpT9Lz92YXWja35r592sNNO9T2reN9dfbLcr7
iRHnU+cFnpVOzsrP4o+ELgKTr7B3FTPC8sEmQyyGgzH1NxR31vbbWKyn/nHce1Nu
ncuhTNRBf8xc/Z7isVPzdrLVayuCwJ6GS0HJLrHL0GVjA3bzn+PZgtWxupa9Usx9
+gFVXkJj0W58q9Y/aFRI6dA+xmY+MOsaRgirVNdBQQD/FOs9IvfxlYfFQOHVCPq2
nwIDAQAB
-----END PUBLIC KEY-----
"""

TEST_SIMPLE_JWT = {
    "ALGORITHM": "RS256",
    "TOKEN_USER_CLASS": "sanaa_common.authentication.TokenUser",
    "SIGNING_KEY": TEST_PRIVATE_KEY,
    "VERIFYING_KEY": TEST_PUBLIC_KEY,
}


def make_token(
    user_id: int, roles: list[str], *, lifetime: timedelta = timedelta(minutes=30)
) -> str:
    """An access token like the ones the auth service issues, signed with the test key.

    The claims are the ones SimpleJWT checks (token_type, exp, iat, jti, user_id) plus
    "roles", which the permissions and the services read from request.auth["roles"].
    """
    now = datetime.now(UTC)
    claims = {
        "token_type": "access",
        "exp": now + lifetime,
        "iat": now,
        "jti": uuid.uuid4().hex,
        "user_id": str(user_id),  # as the auth service writes it (SimpleJWT stores text)
        "roles": list(roles),
    }
    return jwt.encode(claims, TEST_PRIVATE_KEY, algorithm="RS256")


def auth_header(user_id: int, roles: list[str]) -> dict:
    """The keyword argument to send a test token with the DRF test client."""
    return {"HTTP_AUTHORIZATION": f"Bearer {make_token(user_id, roles)}"}
