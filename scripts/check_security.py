"""The live part of the security checklist (task M7.1, docs/security.md).

    python scripts/seed_demo.py           # once: the demo accounts and requests
    python scripts/check_security.py      # against http://localhost, from the repository root

Each line is one point of docs/security.md, checked against the running stack:
  3. the private key is mounted only in the auth container;
  4. through Traefik: a client cannot confirm another client's request, a worker cannot
     call the client endpoints, and only staff moderate posts and requests;
  5. /internal: 404 from outside; from inside the stack 403 without the service token and
     403 with a user token (and 200 with the right service token, so the 403 means something);
  6. RabbitMQ: guest is refused on the management page and on the broker; sanaa works;
  7. secrets: no real value of .env is in the repository or its history, .gitignore covers
     the secret files, and .env.example holds placeholders only;
  8. and the proxy rules of M5.5 (scripts/check_proxy.py): CORS, headers, rate limit.

It needs the stack running with the demo data, Docker, git, and .env (it reads the real
values only to look for them in git, and never prints them). The rate-limit check comes last
waits a minute first, then uses the login budget of this address for a minute. Exit code 0 when every check passes.
"""

from __future__ import annotations

import argparse
import base64
import json
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_proxy  # next to this file
import seed_demo

ROOT = Path(__file__).resolve().parent.parent
PASSWORD = seed_demo.PASSWORD
STAFF = seed_demo.STAFF[1]
AMINE, LYDIA = (phone for _, phone in seed_demo.CLIENTS)
KARIM = seed_demo.WORKERS[0][1]
SECRET_WORDS = ("PASSWORD", "SECRET", "TOKEN")
BUDGET_SECONDS = 61  # 5 logins a minute: the budget is full again after a minute
IGNORED = [".env", "infra/env/s1.env", "infra/keys/jwt_private.pem", "any/folder/server.pem"]

results: list[tuple[str, bool, str]] = []


def record(point: str, title: str, passed: bool, detail: str = "") -> None:
    results.append((point, passed, title))
    suffix = f"  ({detail})" if detail else ""
    print(f"{'PASS' if passed else 'FAIL'}  {point:>2}. {title}{suffix}")


def status_of(api: seed_demo.Api, method: str, path: str, token: str | None, data=None) -> int:
    try:
        api.call(method, path, token, data)
        return 200
    except seed_demo.ApiError as error:
        return error.status


def run(command: list[str], stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(command, input=stdin, capture_output=True, text=True, check=False)


# ---------------------------------------------------------------- 4. roles and owners


def check_roles(api: seed_demo.Api) -> str:
    """Returns a client's token, for the /internal check."""

    def login(phone: str) -> str:
        answer = api.call("POST", "auth/login", data={"identifier": phone, "password": PASSWORD})
        return answer["access"]

    staff, amine, lydia, karim = login(STAFF), login(AMINE), login(LYDIA), login(KARIM)

    # An open request with an applicant (seed_demo makes one), confirmed by the other client.
    target = None
    for owner, other in ((amine, lydia), (lydia, amine)):
        for request in api.items("requests/mine", owner):
            if request["status"] != "open":
                continue
            applications = api.items(f"requests/{request['id']}/applications", owner)
            if applications:
                target = (request["id"], applications[0]["application_id"], other)
                break
        if target:
            break
    if target is None:
        record("4", "a client cannot confirm another client's request", False, "run seed_demo")
    else:
        request_id, application_id, other = target
        code = status_of(api, "POST", f"requests/{request_id}/confirm/{application_id}", other)
        record("4", "a client cannot confirm another client's request", code == 403, f"{code}")

    codes = [
        status_of(api, "GET", "requests/mine", karim),
        status_of(api, "POST", "requests", karim, {}),
    ]
    record("4", "a worker cannot call the client endpoints", codes == [403, 403], f"{codes}")

    posts = [status_of(api, "GET", "staff/posts", token) for token in (amine, karim, staff)]
    record("4", "only staff see the posts to moderate", posts == [403, 403, 200], f"{posts}")
    requests = [status_of(api, "GET", "staff/requests", token) for token in (amine, karim, staff)]
    record(
        "4", "only staff see the requests to moderate", requests == [403, 403, 200], f"{requests}"
    )
    pending = api.items("staff/requests?status=pending", staff)
    if pending:
        decide = [
            status_of(api, "POST", f"staff/requests/{pending[0]['id']}/approve", token)
            for token in (amine, karim)
        ]
        record(
            "4", "a client or a worker cannot approve a request", decide == [403, 403], f"{decide}"
        )
    return amine


# ---------------------------------------------------------------- 5. /internal

INSIDE = """
import json, os, sys, urllib.request, urllib.error
def get(headers):
    request = urllib.request.Request("http://auth:8001/internal/users?ids=1",
                                     headers={"Host": "auth", **headers})
    try:
        return urllib.request.urlopen(request, timeout=5).status
    except urllib.error.HTTPError as error:
        return error.code
user = sys.stdin.read().strip()
print(json.dumps([get({}), get({"Authorization": "Bearer " + user}),
                  get({"X-Service-Token": os.environ["INTERNAL_SERVICE_TOKEN"]})]))
"""


def check_internal(base: str, compose: list[str], user_token: str) -> None:
    outside, _ = check_proxy.request("GET", f"{base}/internal/users?ids=1")
    record("5", "/internal from outside answers 404", outside == 404, f"{outside}")
    answer = run([*compose, "exec", "-T", "jobs", "python", "-c", INSIDE], stdin=user_token)
    try:
        none, user, service = json.loads(answer.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        record("5", "/internal from inside the stack", False, answer.stderr.strip()[-200:])
        return
    record(
        "5", "/internal from inside without the service token answers 403", none == 403, f"{none}"
    )
    record("5", "/internal from inside with a user token answers 403", user == 403, f"{user}")
    record(
        "5",
        "/internal from inside with the service token answers 200",
        service == 200,
        f"{service}",
    )


# ---------------------------------------------------------------- 3. the private key


def check_private_key(compose: list[str]) -> None:
    found = {}
    for service in ("auth", "workers", "jobs", "notifications"):
        answer = run([*compose, "exec", "-T", service, "ls", "/run/secrets"])
        if answer.returncode != 0:
            error = answer.stderr.strip()[-160:]
            record("3", "the private key is mounted in auth only", False, f"{service}: {error}")
            return
        found[service] = "jwt_private_key" in answer.stdout.split()
    others = [service for service in ("workers", "jobs", "notifications") if found[service]]
    record(
        "3",
        "the private key is mounted in auth only",
        found["auth"] and not others,
        f"in auth: {found['auth']}, elsewhere: {others or 'nowhere'}",
    )


# ---------------------------------------------------------------- 6. RabbitMQ

AMQP = """
import json, os, pika
def opens(url):
    try:
        pika.BlockingConnection(pika.URLParameters(url)).close()
        return True
    except pika.exceptions.AMQPError:
        return False
print(json.dumps([opens("amqp://guest:guest@rabbitmq:5672/%2F"),
                  opens("amqp://guest:guest@rabbitmq:5672/sanaa"),
                  opens(os.environ["RABBITMQ_URL"])]))
"""


def management(user: str, password: str, host: str) -> int:
    request = urllib.request.Request(f"http://{host}:15672/api/whoami")
    pair = base64.b64encode(f"{user}:{password}".encode()).decode()
    request.add_header("Authorization", f"Basic {pair}")
    try:
        return urllib.request.urlopen(request, timeout=5).status
    except urllib.error.HTTPError as error:
        return error.code


def check_rabbitmq(env: dict, compose: list[str], host: str) -> None:
    guest = management("guest", "guest", host)
    sanaa = management(env.get("RABBITMQ_USER", "sanaa"), env.get("RABBITMQ_PASSWORD", ""), host)
    record("6", "guest is refused on the management page", guest == 401, f"{guest}")
    record("6", "the sanaa user opens the management page", sanaa == 200, f"{sanaa}")
    answer = run([*compose, "exec", "-T", "outbox", "python", "-c", AMQP])
    try:
        default_vhost, sanaa_vhost, sanaa_user = json.loads(answer.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        record("6", "guest on the broker", False, answer.stderr.strip()[-200:])
        return
    record(
        "6",
        "guest is refused on the broker (default and sanaa virtual hosts)",
        not default_vhost and not sanaa_vhost,
        f"opened: {default_vhost}, {sanaa_vhost}",
    )
    record("6", "the sanaa user connects to the broker", sanaa_user, f"{sanaa_user}")


# ---------------------------------------------------------------- 7. secrets


def read_env(path: Path) -> dict:
    values = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("\"'")
    return values


def is_secret(key: str) -> bool:
    return any(word in key.upper() for word in SECRET_WORDS)


def check_secrets(env: dict) -> None:
    real = [
        value
        for key, value in env.items()
        if is_secret(key) and len(value) >= 8 and "change-me" not in value
    ]
    leaks = 0
    for value in real:
        tree = run(["git", "-C", str(ROOT), "grep", "-F", "-q", "-e", value])
        history = run(["git", "-C", str(ROOT), "log", "--all", "--oneline", "-S", value])
        leaks += (tree.returncode == 0) + bool(history.stdout.strip())
    record(
        "7",
        "no real value of .env is in the repository or its history",
        bool(real) and leaks == 0,
        (
            f"{len(real)} secret values of .env looked for, {leaks} found"
            if real
            else "no real secret in .env to look for"
        ),
    )
    unprotected = [
        path
        for path in IGNORED
        if run(["git", "-C", str(ROOT), "check-ignore", "-q", "--no-index", path]).returncode != 0
    ]
    record(
        "7",
        ".gitignore covers .env, the server env files and the keys",
        not unprotected,
        f"not ignored: {unprotected}" if unprotected else ", ".join(IGNORED),
    )
    examples = [ROOT / ".env.example", *sorted((ROOT / "infra" / "env").glob("*.env.example"))]
    not_placeholders = [
        f"{path.relative_to(ROOT)}: {key}"
        for path in examples
        for key, value in read_env(path).items()
        if is_secret(key) and value and "change-me" not in value
    ]
    record(
        "7",
        "the .env.example files hold placeholders only",
        not not_placeholders,
        f"real-looking: {not_placeholders}" if not_placeholders else f"{len(examples)} file(s)",
    )


# ----------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="http://localhost", help="the Traefik address")
    parser.add_argument("--origin", default="http://localhost:5173", help="an allowed origin")
    parser.add_argument("--compose", default="docker compose", help="how to run docker compose")
    parser.add_argument("--env", default=str(ROOT / ".env"), help="the real .env file")
    args = parser.parse_args(argv)
    base = args.base.rstrip("/")
    compose = shlex.split(args.compose)
    host = urllib.parse.urlparse(base).hostname or "localhost"
    env = read_env(Path(args.env))
    api = seed_demo.Api(f"{base}/api/v1")

    check_private_key(compose)
    user_token = check_roles(api)
    check_internal(base, compose, user_token)
    check_rabbitmq(env, compose, host)
    check_secrets(env)
    # The logins above used part of the login budget of this address (5 a minute): wait until
    # it is full again, so the rate-limit check counts its six logins from zero.
    print(f"--- waiting {BUDGET_SECONDS} s for the login budget, then the proxy rules of M5.5:")
    time.sleep(BUDGET_SECONDS)
    proxy = check_proxy.run(base, args.origin)
    every = proxy and all(passed for _, passed, _ in results)
    print("All security checks pass." if every else "Some security checks fail.")
    return 0 if every else 1


if __name__ == "__main__":
    sys.exit(main())
