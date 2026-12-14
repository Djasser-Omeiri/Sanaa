"""Registration of a service in Consul (task M5.1, section 7 step 6).

Each HTTP service registers itself when its container starts, with a health check on
GET /health and the tags that tell Traefik how to route to it (M5.2). The container's
entrypoint runs:

    python -m sanaa_common.consul run -- <the server command>

which registers, starts the server, and deregisters when the container is stopped (SIGTERM).
Without SERVICE_NAME (the outbox loop, the consumers, a run on a laptop without Consul) it
only starts the command, unchanged.

Everything comes from the environment:
    SERVICE_NAME     auth, workers, jobs or notifications (two instances share it)
    SERVICE_PORT     the port of the server (8001...)
    SERVICE_ADDRESS  the address the others use; when unset, the container's own address,
                     so docker compose up --scale works
    CONSUL_HOST      consul (locally) or the S1 address; CONSUL_PORT defaults to 8500
    ROUTER_RULE      the Traefik rule of the service, e.g. PathPrefix(`/api/v1/auth/`)
    EXTRA_TAGS       more tags, separated by commas (jobs: its reviews router)
"""

from __future__ import annotations

import logging
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field

import requests

logger = logging.getLogger("sanaa_common.consul")

CHECK_INTERVAL = "10s"
CHECK_TIMEOUT = "3s"
DEREGISTER_AFTER = "1m"  # a dead instance disappears by itself
REGISTER_TRIES = 10
RETRY_DELAY = 2.0  # seconds between two tries
WATCH_EVERY = 30.0  # seconds: register again if Consul forgot the service (restarted)
HTTP_TIMEOUT = 3


class ConsulNotReady(Exception):
    """Consul did not accept the registration after every try."""


@dataclass(frozen=True)
class ServiceConfig:
    name: str
    address: str
    port: int
    rule: str = ""
    extra_tags: list[str] = field(default_factory=list)
    consul_url: str = "http://consul:8500"

    @property
    def service_id(self) -> str:
        return f"{self.name}-{self.address}-{self.port}"


def container_address() -> str:
    """The container's own address on its network (what `hostname -i` prints)."""
    return socket.gethostbyname(socket.gethostname())


def config_from_env(env: dict[str, str] | None = None) -> ServiceConfig | None:
    """The service to register, or None when SERVICE_NAME is not set (nothing to register)."""
    env = os.environ if env is None else env
    name = env.get("SERVICE_NAME", "").strip()
    if not name:
        return None
    port = env.get("SERVICE_PORT", "").strip()
    if not port.isdigit():
        raise ValueError("SERVICE_PORT must be set to the port of the server (e.g. 8001).")
    host = env.get("CONSUL_HOST", "").strip()
    if not host:
        raise ValueError("CONSUL_HOST must be set when SERVICE_NAME is (e.g. consul).")
    consul_port = env.get("CONSUL_PORT", "8500").strip() or "8500"
    extra = [tag.strip() for tag in env.get("EXTRA_TAGS", "").split(",") if tag.strip()]
    return ServiceConfig(
        name=name,
        address=env.get("SERVICE_ADDRESS", "").strip() or container_address(),
        port=int(port),
        rule=env.get("ROUTER_RULE", "").strip(),
        extra_tags=extra,
        consul_url=f"http://{host}:{consul_port}",
    )


def service_definition(config: ServiceConfig) -> dict:
    """The body of PUT /v1/agent/service/register."""
    tags = []
    if config.rule:
        tags += ["traefik.enable=true", f"traefik.http.routers.{config.name}.rule={config.rule}"]
    tags += config.extra_tags
    return {
        "ID": config.service_id,
        "Name": config.name,
        "Address": config.address,
        "Port": config.port,
        "Tags": tags,
        "Check": {
            "HTTP": f"http://{config.address}:{config.port}/health",
            # Consul calls the address, but Django only accepts the hosts of ALLOWED_HOSTS:
            # the service name is in it on every service (it is the name the others use).
            "Header": {"Host": [config.name], "Accept": ["application/json"]},
            "Interval": CHECK_INTERVAL,
            "Timeout": CHECK_TIMEOUT,
            "DeregisterCriticalServiceAfter": DEREGISTER_AFTER,
        },
    }


def register_service(
    config: ServiceConfig, *, tries: int = REGISTER_TRIES, delay: float = RETRY_DELAY
) -> None:
    """Register the service, retrying while Consul is not ready yet."""
    url = f"{config.consul_url}/v1/agent/service/register"
    body = service_definition(config)
    last_error = ""
    for attempt in range(1, tries + 1):
        try:
            response = requests.put(url, json=body, timeout=HTTP_TIMEOUT)
            if response.status_code == 200:
                logger.info("Registered %s in Consul (%s).", config.service_id, config.consul_url)
                return
            last_error = f"HTTP {response.status_code}: {response.text[:200]}"
        except requests.RequestException as error:
            last_error = str(error)
        logger.warning("Consul not ready (try %s of %s): %s", attempt, tries, last_error)
        if attempt < tries:
            time.sleep(delay)
    raise ConsulNotReady(f"Could not register {config.service_id}: {last_error}")


def deregister_service(config: ServiceConfig) -> None:
    """Remove the service from Consul. A failure is only logged: the container is stopping,
    and DeregisterCriticalServiceAfter removes it anyway after a minute."""
    url = f"{config.consul_url}/v1/agent/service/deregister/{config.service_id}"
    try:
        response = requests.put(url, timeout=HTTP_TIMEOUT)
        response.raise_for_status()
        logger.info("Deregistered %s from Consul.", config.service_id)
    except requests.RequestException as error:
        logger.warning("Could not deregister %s: %s", config.service_id, error)


def is_registered(config: ServiceConfig) -> bool:
    """True when the Consul agent still knows the service (or cannot be asked right now)."""
    url = f"{config.consul_url}/v1/agent/service/{config.service_id}"
    try:
        return requests.get(url, timeout=HTTP_TIMEOUT).status_code != 404
    except requests.RequestException:
        return True  # Consul is down: nothing to do until it answers again


def _watch(config: ServiceConfig, stopping: threading.Event) -> None:
    # Consul in development mode keeps nothing on disk: after a restart of Consul the service
    # would be gone for good. So the service checks every 30 seconds and registers again.
    while not stopping.wait(WATCH_EVERY):
        if not is_registered(config):
            logger.warning("Consul forgot %s: registering again.", config.service_id)
            try:
                register_service(config, tries=1)
            except ConsulNotReady as error:
                logger.warning("%s", error)


def run(command: list[str], config: ServiceConfig | None) -> int:
    """Register, run the server command, and deregister when the container stops."""
    if config is None:
        os.execvp(command[0], command)  # nothing to register: become the command itself

    register_service(config)
    server = subprocess.Popen(command)
    stopping = threading.Event()

    def stop(signum, _frame):
        if stopping.is_set():
            return
        stopping.set()
        deregister_service(config)  # first leave Consul, so Traefik stops sending traffic
        server.send_signal(signum)  # then let the server finish its requests

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    threading.Thread(target=_watch, args=(config, stopping), daemon=True).start()

    code = server.wait()
    if not stopping.is_set():  # the server died by itself: leave Consul too
        stopping.set()
        deregister_service(config)
    return code


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    args = sys.argv[1:] if argv is None else argv
    action = args[0] if args else ""
    if action == "run":
        command = args[1:]
        if command[:1] == ["--"]:
            command = command[1:]
        if not command:
            print("usage: python -m sanaa_common.consul run -- <command>", file=sys.stderr)
            return 2
        try:
            return run(command, config_from_env())
        except (ValueError, ConsulNotReady) as error:
            logger.error("%s", error)
            return 1
    if action in ("register", "deregister"):
        config = config_from_env()
        if config is None:
            logger.error("SERVICE_NAME is not set: nothing to %s.", action)
            return 1
        try:
            register_service(config) if action == "register" else deregister_service(config)
        except ConsulNotReady as error:
            logger.error("%s", error)
            return 1
        return 0
    print(
        "usage: python -m sanaa_common.consul {run -- <command> | register | deregister}",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
