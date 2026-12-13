"""M3.5, consumer side: workers/clients.py reads the auth answer of its contract.

The example of the users schema goes through the real calls layer (requests.get is the only
thing replaced), and get_user_names must give back the plain data. To be reviewed by Kamel,
who owns this folder.
"""

import pytest
from sanaa_common import calls, contracts

from apps.workers import clients


class _Answer:
    def __init__(self, data, status=200):
        self.status_code, self._data = status, data

    def json(self):
        return self._data


@pytest.fixture
def auth_answers(fake_auth, monkeypatch, settings):
    """The real call_service (the fake auth undone), with requests.get playing auth."""
    monkeypatch.undo()
    settings.SERVICE_URLS = {"auth": "http://auth.test:8001"}
    sent = []

    def install(data):
        def get(url, params=None, headers=None, timeout=None):
            sent.append((url, params))
            return _Answer(data)

        monkeypatch.setattr(calls.requests, "get", get)
        return sent

    return install


def test_get_user_names_reads_the_users_contract(auth_answers):
    example = contracts.examples("users")[0]
    sent = auth_answers(example)

    names = clients.get_user_names(user_ids=[row["id"] for row in example] + [999])

    assert sent == [("http://auth.test:8001/internal/users", {"ids": "3,8,999"})]
    assert names == {
        row["id"]: clients.UserName(user_id=row["id"], full_name=row["full_name"])
        for row in example
    }
    # the phone is in the answer but workers never keeps it
    assert all(not hasattr(name, "phone") for name in names.values())


def test_the_fake_auth_of_the_tests_follows_the_contract_too():
    """The other tests run against tests/fake_auth.py: it must answer like the real auth."""
    from tests import fake_auth

    fake_auth.reset()
    users = [
        fake_auth.register_user(full_name="A", role="worker", phone="0555000001").user,
        fake_auth.register_user(full_name="B", role="client", phone="0555000002").user,
    ]
    contracts.validate("users", fake_auth.internal_users([u.id for u in users]))
