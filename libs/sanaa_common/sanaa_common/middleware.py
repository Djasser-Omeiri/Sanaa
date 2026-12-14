"""Request id (M1.1): one id follows a request through every service and every log line.

The middleware reads ``X-Request-Id`` (sent by Traefik or by the service that calls us) or
creates one, sends it back on the response, and keeps it in a context variable.
``RequestIdLogFilter`` copies it onto every log record, so the log format can show
``%(request_id)s``. A service client forwards it with ``get_request_id()``.
"""

import logging
import re
import uuid
from contextvars import ContextVar

HEADER = "X-Request-Id"

# Accept only a short, safe id from outside, so nobody can write fake lines into our logs.
_VALID_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_request_id: ContextVar[str] = ContextVar("request_id", default="-")


def get_request_id() -> str:
    """The id of the request being handled, or "-" outside a request."""
    return _request_id.get()


class RequestIdMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        sent = request.headers.get(HEADER, "")
        request_id = sent if _VALID_ID.match(sent) else uuid.uuid4().hex
        request.request_id = request_id
        token = _request_id.set(request_id)
        try:
            response = self.get_response(request)
        finally:
            _request_id.reset(token)
        response[HEADER] = request_id
        return response


class RequestIdLogFilter(logging.Filter):
    def filter(self, record):
        record.request_id = get_request_id()
        return True


def _instance_name() -> str:
    import socket

    return socket.gethostname()


class InstanceHeaderMiddleware:
    """Expose which instance handled the request (M5.3 load-balancing proof)."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.instance = _instance_name()

    def __call__(self, request):
        response = self.get_response(request)
        response["X-Served-By"] = self.instance
        return response
