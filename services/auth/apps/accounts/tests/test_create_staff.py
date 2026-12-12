"""manage.py create_staff (M3.1): the only way to create staff."""

from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from apps.accounts import selectors
from apps.accounts.models import User

PASSWORD = "Str0ng-Pass-2026"

pytestmark = pytest.mark.django_db


def run(*args):
    out = StringIO()
    call_command("create_staff", *args, stdout=out)
    return out.getvalue()


def test_creates_a_staff_user_that_can_log_in(api_client):
    out = run("--phone", "0555100000", "--password", PASSWORD, "--full-name", "Demo Staff")
    assert "created" in out
    user = User.objects.get(phone="0555100000")
    assert selectors.user_has_role(user_id=user.id, role="staff")
    assert user.check_password(PASSWORD)
    assert not user.is_staff and not user.is_superuser  # app staff, not a Django admin
    r = api_client.post(
        "/api/v1/auth/login", {"identifier": "0555100000", "password": PASSWORD}, format="json"
    )
    assert r.status_code == 200


def test_works_with_an_email():
    run("--email", "Mod@X.com", "--password", PASSWORD, "--full-name", "Moderator")
    user = User.objects.get(email="mod@x.com")
    assert selectors.user_has_role(user_id=user.id, role="staff")


def test_running_twice_changes_nothing():
    run("--phone", "0555100000", "--password", PASSWORD, "--full-name", "Demo Staff")
    out = run("--phone", "0555 10 00 00", "--password", "Other-Pass-2026", "--full-name", "Other")
    assert "Nothing was changed" in out
    assert User.objects.filter(phone="0555100000").count() == 1
    assert User.objects.get(phone="0555100000").check_password(PASSWORD)


def test_does_not_turn_an_existing_client_into_staff(api_client):
    api_client.post(
        "/api/v1/auth/register",
        {"full_name": "A", "phone": "0555100001", "password": PASSWORD, "role": "client"},
        format="json",
    )
    run("--phone", "0555100001", "--password", PASSWORD, "--full-name", "A")
    user = User.objects.get(phone="0555100001")
    assert not selectors.user_has_role(user_id=user.id, role="staff")


@pytest.mark.parametrize(
    "args",
    [
        ("--password", PASSWORD, "--full-name", "X"),  # no phone and no email
        ("--phone", "0555100000", "--password", "123", "--full-name", "X"),  # weak password
    ],
)
def test_refuses_bad_input(args):
    with pytest.raises(CommandError):
        run(*args)
    assert not User.objects.exists()


def test_registration_never_gives_the_staff_role(api_client):
    r = api_client.post(
        "/api/v1/auth/register",
        {"full_name": "A", "phone": "0555100002", "password": PASSWORD, "role": "staff"},
        format="json",
    )
    assert r.status_code == 400  # "staff" is not a choice of the registration form
