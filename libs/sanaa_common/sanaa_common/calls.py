"""Calls from one service to another (M2.2, section 7 step 2).

call_service (GET) and post_service (POST, M3.2) are the only ways a service talks to another
one. The clients.py of each service wrap them in functions with the same names and arguments
as today's selectors, so the rest of the code does not know that a network is involved.

Where a service lives: Consul tells (M5.4, sanaa_common.discovery). A call asks for the
passing instances of the service by name and uses them in turn; no address is written in the
code. Without CONSUL_HOST (unit tests) the address comes from settings.SERVICE_URLS.

Rules:
- Every call sends the shared service token (X-Service-Token) and the id of the request being
  handled (X-Request-Id), so one id follows a click through every service and log line.
- Timeouts: 1 second to connect, 3 seconds to read. A slow service never blocks a page.
- No retry. A read is not retried silently, and a write is never retried. One exception, which
  is not a retry: when the connection to an instance cannot even be opened (stopped,
  crashed), nothing reached it, so the call goes to the next instance, and the dead one is
  dropped from the kept Consul answer (M5.4).
- A call to an address found in Consul sends "Host: <service name>": the address is an IP,
  and Django accepts only the names in ALLOWED_HOSTS (compose puts the service name there).
- 404 gives None (like today's selectors: "no profile", "unknown user").
- Any other problem (no answer, timeout, an error status, a body that is not JSON) raises
  ServiceUnavailable, which the exception handler turns into 503 {"message": ...}.
"""

import logging

import requests
from django.conf import settings
from urllib3.exceptions import ConnectTimeoutError

from sanaa_common import discovery
from sanaa_common.internal import HEADER as SERVICE_TOKEN_HEADER
from sanaa_common.middleware import HEADER as REQUEST_ID_HEADER
from sanaa_common.middleware import get_request_id

logger = logging.getLogger(__name__)

TIMEOUT = (1, 3)  # seconds to connect, seconds to read


def service_url(service: str) -> str:
    """The base address of one instance of a service: from Consul (M5.4), in turn."""
    return discovery.discover(service)


def _headers() -> dict:
    headers = {SERVICE_TOKEN_HEADER: getattr(settings, "INTERNAL_SERVICE_TOKEN", "")}
    request_id = get_request_id()
    if request_id != "-":  # "-" means: not inside a request (a command, a test)
        headers[REQUEST_ID_HEADER] = request_id
    return headers


def _never_sent(error: requests.RequestException) -> bool:
    """True when the connection could not even be opened (refused, unknown name, connect
    timeout): the request never reached the instance, so another one may take it."""
    if isinstance(error, requests.ConnectTimeout):
        return True
    reason = error.args[0] if error.args else None
    reason = getattr(reason, "reason", reason)  # urllib3's MaxRetryError wraps the cause
    return isinstance(error, requests.ConnectionError) and isinstance(reason, ConnectTimeoutError)


def _send(method: str, service: str, path: str, **kwargs):
    send = requests.get if method == "GET" else requests.post
    tried = []
    while True:
        base = service_url(service)
        if base in tried:  # every instance we know failed to connect
            raise discovery.unavailable(service)
        tried.append(base)
        headers = _headers()
        if discovery.uses_consul():
            headers["Host"] = service
        try:
            response = send(base + path, headers=headers, timeout=TIMEOUT, **kwargs)
            break
        except requests.RequestException as exc:
            if discovery.uses_consul() and _never_sent(exc):
                logger.warning(
                    "Call to %s %s %s: %s cannot be reached", service, method, path, base
                )
                discovery.forget(service, base)
                continue  # nothing was sent: the next instance takes the call
            logger.warning("Call to %s %s %s failed: %s", service, method, path, exc)
            raise discovery.unavailable(service) from None

    if response.status_code == 404:
        return None
    if response.status_code >= 400:
        logger.warning("Call to %s %s %s answered %s", service, method, path, response.status_code)
        raise discovery.unavailable(service)
    try:
        return response.json()
    except ValueError:
        logger.warning("Call to %s %s %s did not answer JSON", service, method, path)
        raise discovery.unavailable(service) from None


def call_service(service: str, path: str, params: dict | None = None):
    """GET path on another service and return the decoded JSON, or None for a 404.

    Raises ServiceUnavailable (503) when the service does not answer in time or answers
    with an error.
    """
    return _send("GET", service, path, params=params)


def post_service(service: str, path: str, data: dict | None = None):
    """POST data (as JSON) to another service; same rules as call_service (M3.2).

    Never retried: a write that may have happened is not sent twice. Returns the decoded JSON
    answer, or None for a 404.
    """
    return _send("POST", service, path, json=data or {})
