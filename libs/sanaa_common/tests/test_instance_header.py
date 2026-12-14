"""M5.3: X-Served-By shows which instance answered (the load-balancing proof)."""

import socket

from django.http import HttpResponse
from django.test import RequestFactory

from sanaa_common.middleware import InstanceHeaderMiddleware


def test_every_answer_names_the_instance_that_served_it(monkeypatch):
    monkeypatch.setattr(socket, "gethostname", lambda: "workers-abc123")
    handler = InstanceHeaderMiddleware(lambda request: HttpResponse(status=401))

    response = handler(RequestFactory().get("/api/v1/trades"))

    # Errors too: a refused request still shows which instance refused it.
    assert response.status_code == 401
    assert response["X-Served-By"] == "workers-abc123"
