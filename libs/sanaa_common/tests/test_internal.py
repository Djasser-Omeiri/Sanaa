"""InternalOnly and the id parsers."""

import pytest

from sanaa_common.exceptions import ApplicationError
from sanaa_common.internal import parse_id, parse_ids


def test_internal_view_with_the_right_token(api_client):
    r = api_client.get("/internal/thing", HTTP_X_SERVICE_TOKEN="test-internal-token")
    assert r.status_code == 200


@pytest.mark.parametrize("headers", [{}, {"HTTP_X_SERVICE_TOKEN": "wrong"}])
def test_internal_view_refuses_no_token_or_a_wrong_one(api_client, headers):
    assert api_client.get("/internal/thing", **headers).status_code == 403


def test_internal_view_refuses_everything_when_no_token_is_configured(api_client, settings):
    settings.INTERNAL_SERVICE_TOKEN = ""
    assert api_client.get("/internal/thing", HTTP_X_SERVICE_TOKEN="").status_code == 403


def test_a_user_token_does_not_open_an_internal_view(api_client):
    from sanaa_common.testing import auth_header

    assert api_client.get("/internal/thing", **auth_header(1, ["staff"])).status_code == 403


def test_parse_ids():
    assert parse_ids("3,1, 2") == [3, 1, 2]
    assert parse_ids("") == []
    assert parse_ids(None) == []
    assert parse_id("7", name="trade_id") == 7


@pytest.mark.parametrize("raw", ["1,abc", "0", "-1", "99999999999999999999"])
def test_parse_ids_refuses_bad_values(raw):
    with pytest.raises(ApplicationError):
        parse_ids(raw)


@pytest.mark.parametrize("raw", [None, "", "abc", "0"])
def test_parse_id_refuses_bad_values(raw):
    with pytest.raises(ApplicationError):
        parse_id(raw, name="trade_id")
