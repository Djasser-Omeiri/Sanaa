"""Registration in Consul (M5.1), with a mocked Consul: no Consul runs in the tests."""

import os
import signal
import sys
import threading
from unittest import mock

import pytest
import requests

from sanaa_common import consul

ENV = {
    "SERVICE_NAME": "jobs",
    "SERVICE_ADDRESS": "10.0.0.4",
    "SERVICE_PORT": "8003",
    "CONSUL_HOST": "consul",
    "ROUTER_RULE": "PathPrefix(`/api/v1/requests`)",
    "EXTRA_TAGS": (
        "traefik.http.routers.jobs-reviews.rule=PathRegexp(`^/api/v1/workers/[0-9]+/reviews`),"
        " traefik.http.routers.jobs-reviews.priority=300"
    ),
}


def answer(status: int = 200) -> mock.Mock:
    return mock.Mock(status_code=status, text="", raise_for_status=mock.Mock())


def test_the_payload_has_every_field_consul_and_traefik_need():
    config = consul.config_from_env(ENV)
    body = consul.service_definition(config)

    assert body["ID"] == "jobs-10.0.0.4-8003"
    assert body["Name"] == "jobs"
    assert body["Address"] == "10.0.0.4"
    assert body["Port"] == 8003
    assert body["Tags"] == [
        "traefik.enable=true",
        "traefik.http.routers.jobs.rule=PathPrefix(`/api/v1/requests`)",
        "traefik.http.routers.jobs-reviews.rule=PathRegexp(`^/api/v1/workers/[0-9]+/reviews`)",
        "traefik.http.routers.jobs-reviews.priority=300",
    ]
    check = body["Check"]
    assert check["HTTP"] == "http://10.0.0.4:8003/health"
    assert check["Interval"] == "10s"
    assert check["DeregisterCriticalServiceAfter"] == "1m"
    # Django refuses a Host that is not in ALLOWED_HOSTS: the check sends the service name.
    assert check["Header"]["Host"] == ["jobs"]


def test_two_instances_get_different_ids_and_the_same_name():
    one = consul.config_from_env({**ENV, "SERVICE_NAME": "workers", "SERVICE_PORT": "8002"})
    two = consul.config_from_env({**ENV, "SERVICE_NAME": "workers", "SERVICE_PORT": "8012"})
    assert one.service_id != two.service_id
    assert one.name == two.name == "workers"


def test_without_service_address_the_container_address_is_used():
    env = {key: value for key, value in ENV.items() if key != "SERVICE_ADDRESS"}
    with mock.patch.object(consul, "container_address", return_value="172.18.0.9"):
        config = consul.config_from_env(env)
    assert config.address == "172.18.0.9"
    assert config.service_id == "jobs-172.18.0.9-8003"


def test_without_service_name_there_is_nothing_to_register():
    assert consul.config_from_env({"CONSUL_HOST": "consul"}) is None


def test_a_missing_port_or_consul_host_is_a_clear_error():
    with pytest.raises(ValueError, match="SERVICE_PORT"):
        consul.config_from_env({**ENV, "SERVICE_PORT": ""})
    with pytest.raises(ValueError, match="CONSUL_HOST"):
        consul.config_from_env({**ENV, "CONSUL_HOST": ""})


def test_register_sends_the_definition_to_the_agent():
    config = consul.config_from_env(ENV)
    with mock.patch.object(consul.requests, "put", return_value=answer()) as put:
        consul.register_service(config)
    url = put.call_args.args[0]
    assert url == "http://consul:8500/v1/agent/service/register"
    assert put.call_args.kwargs["json"] == consul.service_definition(config)


def test_a_consul_that_is_not_ready_is_retried():
    config = consul.config_from_env(ENV)
    replies = [requests.ConnectionError("refused"), answer(500), answer(200)]
    with mock.patch.object(consul.requests, "put", side_effect=replies) as put:
        consul.register_service(config, tries=5, delay=0)
    assert put.call_count == 3


def test_registration_gives_up_after_every_try():
    config = consul.config_from_env(ENV)
    with mock.patch.object(consul.requests, "put", side_effect=requests.ConnectionError("x")):
        with pytest.raises(consul.ConsulNotReady):
            consul.register_service(config, tries=3, delay=0)


def test_deregister_uses_the_service_id_and_never_raises():
    config = consul.config_from_env(ENV)
    with mock.patch.object(consul.requests, "put", return_value=answer()) as put:
        consul.deregister_service(config)
    assert put.call_args.args[0] == (
        "http://consul:8500/v1/agent/service/deregister/jobs-10.0.0.4-8003"
    )
    with mock.patch.object(consul.requests, "put", side_effect=requests.ConnectionError("x")):
        consul.deregister_service(config)  # only logged: the container is stopping anyway


@pytest.mark.skipif(sys.platform == "win32", reason="SIGTERM to a child process is POSIX only")
def test_deregister_is_called_on_sigterm_and_the_server_is_stopped():
    config = consul.config_from_env(ENV)
    server = [sys.executable, "-c", "import time; time.sleep(30)"]
    previous = signal.getsignal(signal.SIGTERM), signal.getsignal(signal.SIGINT)
    timer = threading.Timer(1.0, os.kill, args=(os.getpid(), signal.SIGTERM))
    try:
        with (
            mock.patch.object(consul, "register_service") as register,
            mock.patch.object(consul, "deregister_service") as deregister,
        ):
            timer.start()
            code = consul.run(server, config)
    finally:
        timer.cancel()
        signal.signal(signal.SIGTERM, previous[0])
        signal.signal(signal.SIGINT, previous[1])
    register.assert_called_once_with(config)
    deregister.assert_called_once_with(config)
    assert code == -signal.SIGTERM  # the server got the signal and stopped


def test_a_server_that_dies_by_itself_leaves_consul_too():
    config = consul.config_from_env(ENV)
    previous = signal.getsignal(signal.SIGTERM), signal.getsignal(signal.SIGINT)
    try:
        with (
            mock.patch.object(consul, "register_service"),
            mock.patch.object(consul, "deregister_service") as deregister,
        ):
            code = consul.run([sys.executable, "-c", "raise SystemExit(3)"], config)
    finally:
        signal.signal(signal.SIGTERM, previous[0])
        signal.signal(signal.SIGINT, previous[1])
    assert code == 3
    deregister.assert_called_once_with(config)


def test_a_forgotten_service_is_registered_again():
    config = consul.config_from_env(ENV)
    stopping = threading.Event()
    with (
        mock.patch.object(consul, "WATCH_EVERY", 0.01),
        mock.patch.object(consul.requests, "get", return_value=answer(404)),
        mock.patch.object(
            consul, "register_service", side_effect=lambda *a, **k: stopping.set()
        ) as register,
    ):
        consul._watch(config, stopping)
    register.assert_called_once_with(config, tries=1)


def test_the_command_line_rejects_a_missing_command():
    assert consul.main(["run", "--"]) == 2
    assert consul.main(["something"]) == 2
