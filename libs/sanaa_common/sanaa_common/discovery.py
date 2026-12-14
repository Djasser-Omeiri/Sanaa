"""Finding another service by its name, through Consul (task M5.4).

The second use of Consul that the brief names: the services register themselves (M5.1) and
find each other here. No address of a service is written in the code or in a compose file:
call_service("workers", ...) asks discover("workers"), which asks Consul

    GET http://<CONSUL_HOST>:<CONSUL_PORT>/v1/health/service/workers?passing=true

for the instances whose health check passes, and returns one of them in turn
("http://<address>:<port>"), so two instances share the calls. The answer is kept ten
seconds, so a page that makes five calls asks Consul once, not five times.

- No instance passing: ServiceUnavailable (503), the same as a timeout.
- Consul does not answer: the last known instances are used for ten more seconds (they
  probably still work); without any, ServiceUnavailable.
- An instance that cannot even be connected to (stopped, crashed) is dropped from the kept
  answer at once, so the next call goes to another instance (calls.py, forget()).

Without CONSUL_HOST in the settings (unit tests, a service run alone outside Docker), the
address comes from settings.SERVICE_URLS, e.g. {"workers": "<base URL of workers>"}.
"""

from __future__ import annotations

import itertools
import logging
import threading
import time

import requests
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from sanaa_common.exceptions import ServiceUnavailable

logger = logging.getLogger(__name__)

CACHE_SECONDS = 10.0
CONSUL_TIMEOUT = (1, 2)  # seconds to connect, seconds to read

# {service: (time until which the answer is fresh, [base URLs])}, per process. gunicorn runs
# several processes: each one keeps its own answer and its own turn.
_answers: dict[str, tuple[float, list[str]]] = {}
_turns: dict[str, itertools.count] = {}
_lock = threading.Lock()
_clock = time.monotonic  # replaced by the tests


def unavailable(service: str) -> ServiceUnavailable:
    return ServiceUnavailable(f"The {service} service is not available. Try again later.")


def consul_url() -> str | None:
    """The address of Consul's HTTP API, or None when CONSUL_HOST is not set."""
    host = (getattr(settings, "CONSUL_HOST", "") or "").strip()
    if not host:
        return None
    port = getattr(settings, "CONSUL_PORT", 8500) or 8500
    return f"http://{host}:{port}"


def uses_consul() -> bool:
    return consul_url() is not None


def configured_url(service: str) -> str:
    """Without Consul: the base address of a service from settings.SERVICE_URLS."""
    url = (getattr(settings, "SERVICE_URLS", {}) or {}).get(service)
    if not url:
        raise ImproperlyConfigured(
            f'Set CONSUL_HOST, or give SERVICE_URLS an address for the "{service}" service.'
        )
    return url.rstrip("/")


def ask_consul(base: str, service: str) -> list[str]:
    """The base URLs of the passing instances of a service, in a stable order."""
    response = requests.get(
        f"{base}/v1/health/service/{service}",
        params={"passing": "true"},
        timeout=CONSUL_TIMEOUT,
    )
    response.raise_for_status()
    urls = set()
    for entry in response.json():
        registered = entry.get("Service") or {}
        # An empty service address means "the address of the node" (Consul's rule).
        address = registered.get("Address") or (entry.get("Node") or {}).get("Address")
        port = registered.get("Port")
        if address and port:
            urls.add(f"http://{address}:{port}")
    return sorted(urls)


def instances(service: str) -> list[str]:
    """The passing instances of a service: the kept answer, or a new one from Consul."""
    now = _clock()
    with _lock:
        kept = _answers.get(service)
    if kept and kept[0] > now:
        return kept[1]
    try:
        urls = ask_consul(consul_url(), service)
    except (requests.RequestException, ValueError) as error:
        if kept and kept[1]:
            logger.warning(
                "Consul did not answer (%s): using the last known %s instances.", error, service
            )
            with _lock:
                _answers[service] = (now + CACHE_SECONDS, kept[1])
            return kept[1]
        logger.warning("Consul did not answer (%s): %s cannot be found.", error, service)
        raise unavailable(service) from None
    with _lock:
        if urls:
            _answers[service] = (now + CACHE_SECONDS, urls)
        else:
            _answers.pop(service, None)  # nothing kept: the next call asks again
    return urls


def discover(service: str) -> str:
    """The base URL of one instance of a service, taking the passing instances in turn.

    Raises ServiceUnavailable (503) when no instance passes its health check.
    """
    if not uses_consul():
        return configured_url(service)
    urls = instances(service)
    if not urls:
        logger.warning("No passing instance of %s in Consul.", service)
        raise unavailable(service)
    with _lock:
        turn = next(_turns.setdefault(service, itertools.count()))
    return urls[turn % len(urls)]


def forget(service: str, url: str) -> None:
    """Drop an instance that could not be connected to from the kept answer."""
    with _lock:
        kept = _answers.get(service)
        if not kept or url not in kept[1]:
            return
        others = [other for other in kept[1] if other != url]
        if others:
            _answers[service] = (kept[0], others)
        else:
            _answers.pop(service)  # none left: the next call asks Consul again
    logger.warning("%s at %s does not answer: not used until Consul is asked again.", service, url)


def clear() -> None:
    """Forget every kept answer and turn (for the tests)."""
    with _lock:
        _answers.clear()
        _turns.clear()
