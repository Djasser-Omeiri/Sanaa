"""Calls from one service to another (M2.2, section 7 step 2).

call_service (GET) and post_service (POST, M3.2) are the only ways a service talks to another
one. The clients.py of each service wrap them in functions with the same names and arguments
as today's selectors, so the rest of the code does not know that a network is involved.

Where a service lives: settings.SERVICE_URLS, for example
    SERVICE_URLS = {"auth": "http://100.x.y.z:8001", "workers": "http://100.x.y.z:8002"}
Consul replaces this lookup in M5.4; the callers do not change.

Rules:
- Every call sends the shared service token (X-Service-Token) and the id of the request being
  handled (X-Request-Id), so one id follows a click through every service and log line.
- Timeouts: 1 second to connect, 3 seconds to read. A slow service never blocks a page.
- No retry. A read is not retried silently, and a write is never retried.
- 404 gives None (like today's selectors: "no profile", "unknown user").
- Any other problem (no answer, timeout, an error status, a body that is not JSON) raises
  ServiceUnavailable, which the exception handler turns into 503 {"message": ...}.
"""

import logging

import requests
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from sanaa_common.exceptions import ServiceUnavailable
from sanaa_common.internal import HEADER as SERVICE_TOKEN_HEADER
from sanaa_common.middleware import HEADER as REQUEST_ID_HEADER
from sanaa_common.middleware import get_request_id

logger = logging.getLogger(__name__)

TIMEOUT = (1, 3)  # seconds to connect, seconds to read


def service_url(service: str) -> str:
    """The base address of a service, from settings.SERVICE_URLS (Consul from M5.4)."""
    urls = getattr(settings, "SERVICE_URLS", {}) or {}
    url = urls.get(service)
    if not url:
        raise ImproperlyConfigured(f'SERVICE_URLS has no address for the "{service}" service.')
    return url.rstrip("/")


def _headers() -> dict:
    headers = {SERVICE_TOKEN_HEADER: getattr(settings, "INTERNAL_SERVICE_TOKEN", "")}
    request_id = get_request_id()
    if request_id != "-":  # "-" means: not inside a request (a command, a test)
        headers[REQUEST_ID_HEADER] = request_id
    return headers


def _send(method: str, service: str, path: str, **kwargs):
    url = service_url(service) + path
    message = f"The {service} service is not available. Try again later."
    send = requests.get if method == "GET" else requests.post
    try:
        response = send(url, headers=_headers(), timeout=TIMEOUT, **kwargs)
    except requests.RequestException as exc:
        logger.warning("Call to %s %s %s failed: %s", service, method, path, exc)
        raise ServiceUnavailable(message) from None

    if response.status_code == 404:
        return None
    if response.status_code >= 400:
        logger.warning("Call to %s %s %s answered %s", service, method, path, response.status_code)
        raise ServiceUnavailable(message)
    try:
        return response.json()
    except ValueError:
        logger.warning("Call to %s %s %s did not answer JSON", service, method, path)
        raise ServiceUnavailable(message) from None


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
