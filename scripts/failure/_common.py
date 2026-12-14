from __future__ import annotations

import json
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AUTH = "http://localhost:8001/api/v1"
JOBS = "http://localhost:8003/api/v1"
WORKERS = "http://localhost:8002/api/v1"
NOTIFICATIONS = "http://localhost:8004/api/v1"
PASSWORD = "Demo-Pass-2026"


def run(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(args, cwd=ROOT, text=True, capture_output=True, check=False)
    if check and result.returncode != 0:
        raise SystemExit(f"command failed: {' '.join(args)}\n{result.stdout}\n{result.stderr}")
    return result


def compose(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return run("docker", "compose", *args, check=check)


def sql(service: str, query: str) -> str:
    db = {
        "jobs": ("jobs-db", "jobs", "jobs"),
        "workers": ("workers-db", "workers", "workers"),
        "notifications": ("notifications-db", "notifications", "notifications"),
    }[service]
    container, user, name = db
    result = compose(
        "exec", "-T", container, "psql", "-U", user, "-d", name, "-t", "-A", "-c", query
    )
    return result.stdout.strip()


def api(method: str, url: str, token: str | None = None, payload: dict | None = None):
    data = None if payload is None else json.dumps(payload).encode()
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if payload is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = response.read()
            return response.status, (json.loads(body) if body else None)
    except urllib.error.HTTPError as error:
        body = error.read()
        try:
            parsed = json.loads(body) if body else None
        except (json.JSONDecodeError, UnicodeDecodeError):
            parsed = body.decode(errors="replace")
        return error.code, parsed


def wait_for(predicate, *, timeout: float = 90, interval: float = 1.0, label: str = "condition"):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = predicate()
        if last:
            return last
        time.sleep(interval)
    raise AssertionError(f"timeout waiting for {label}; last={last!r}")


def login(phone: str, password: str = PASSWORD) -> str:
    status, body = api(
        "POST",
        f"{AUTH}/auth/login",
        payload={"identifier": phone, "password": password},
    )
    if status != 200:
        raise SystemExit(f"login failed for {phone}: {status} {body}")
    return body["access"]


def ensure_user(name: str, phone: str, role: str, password: str = PASSWORD) -> str:
    status, body = api(
        "POST",
        f"{AUTH}/auth/register",
        payload={"full_name": name, "phone": phone, "password": password, "role": role},
    )
    if status == 201:
        return body["access"]
    if status in (400, 401, 409):
        return login(phone, password)
    raise SystemExit(f"cannot create/login {phone}: {status} {body}")


def ensure_worker_profile(token: str, trade_id: int) -> None:
    status, body = api(
        "POST",
        f"{WORKERS}/workers/me/profile",
        token=token,
        payload={
            "bio": "failure test worker",
            "base_latitude": "36.753800",
            "base_longitude": "3.058900",
            "search_radius_km": 20,
            "trade_ids": [trade_id],
        },
    )
    if status not in (201, 400, 409):
        raise SystemExit(f"profile creation failed: {status} {body}")


def ensure_trade_id() -> int:
    row = sql("workers", "select id from workers_trade order by id limit 1;")
    return int(row.splitlines()[0])


def create_approved_request(client_token: str, trade_id: int, description: str) -> int:
    status, body = api(
        "POST",
        f"{JOBS}/requests",
        token=client_token,
        payload={
            "trade_id": trade_id,
            "description": description,
            "latitude": "36.753800",
            "longitude": "3.058900",
            "general_area": "Bab Ezzouar",
        },
    )
    if status != 201:
        raise SystemExit(f"request creation failed: {status} {body}")
    request_id = body["id"]
    sql("jobs", f"update jobs_jobrequest set moderation_status='approved' where id={request_id};")
    return request_id


def publish_raw(routing_key: str, body: dict) -> None:
    payload = json.dumps(body)
    script = r"""
import json, os, pika
body = json.loads(os.environ['BODY'])
params = pika.URLParameters(os.environ['RABBITMQ_URL'])
conn = pika.BlockingConnection(params)
ch = conn.channel()
ch.basic_publish(exchange='sanaa.events', routing_key=os.environ['ROUTING_KEY'], body=json.dumps(body).encode(), properties=pika.BasicProperties(delivery_mode=2, content_type='application/json'))
conn.close()
print('published')
"""
    result = run(
        "docker",
        "compose",
        "exec",
        "-T",
        "-e",
        f"BODY={payload}",
        "-e",
        f"ROUTING_KEY={routing_key}",
        "notifications-consumer",
        "python",
        "-c",
        script,
    )
    if "published" not in (result.stdout + result.stderr):
        raise SystemExit(result.stdout + result.stderr)


def rabbitmqctl(*args: str) -> str:
    result = run("docker", "compose", "exec", "-T", "rabbitmq", "rabbitmqctl", "-p", "sanaa", *args)
    return result.stdout


def queue_count(name: str) -> int:
    out = rabbitmqctl("list_queues", "name", "messages", "-q")
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0] == name:
            return int(parts[1])
    return 0


def wait_for_queue_empty(name: str, *, timeout: float = 30, interval: float = 1.0) -> None:
    wait_for(
        lambda: queue_count(name) == 0,
        timeout=timeout,
        interval=interval,
        label=f"{name} empty",
    )
