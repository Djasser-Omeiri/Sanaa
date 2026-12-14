from __future__ import annotations

import argparse
import json
import shlex
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
import zlib

PASSWORD = "Demo-Pass-2026"
STAFF = ("Demo Staff", "0555100000")
CLIENTS = [("Amine Benali", "0555100001"), ("Lydia Hamidi", "0555100002")]
# name, phone, trade, bio, latitude, longitude
WORKERS = [
    ("Karim Mansouri", "0555100011", "Plumber", "Plumber for 12 years.", "36.753800", "3.058900"),
    (
        "Yacine Boudiaf",
        "0555100012",
        "Electrician",
        "Home wiring and repairs.",
        "36.745000",
        "3.070000",
    ),
    ("Samir Ouali", "0555100013", "Plumber", "Bathrooms and kitchens.", "36.760000", "3.050000"),
]
COLORS = [(192, 57, 43), (41, 128, 185), (39, 174, 96)]
STAFF_COMMAND = "docker compose exec -T auth python manage.py create_staff"

# The seven requests: (client, trade, description, area, what happens to it).
# "workers" applies them; "hire" confirms the first one; "review" completes and rates.
REQUESTS = [
    ("Amine Benali", "Plumber", "The kitchen tap is leaking.", "Bab Ezzouar", {}),
    (
        "Lydia Hamidi",
        "Plumber",
        "Blocked bathroom drain.",
        "El Harrach",
        {"workers": ["Karim Mansouri", "Samir Ouali"]},
    ),
    (
        "Amine Benali",
        "Plumber",
        "Water heater to replace.",
        "Hussein Dey",
        {"workers": ["Karim Mansouri"], "hire": True},
    ),
    (
        "Amine Benali",
        "Plumber",
        "Pipe repair in the bathroom.",
        "Alger Centre",
        {"workers": ["Karim Mansouri"], "hire": True, "review": (5, "Good work.")},
    ),
    (
        "Lydia Hamidi",
        "Plumber",
        "Leak under the sink.",
        "Alger Centre",
        {"workers": ["Karim Mansouri"], "hire": True, "review": (4, "Good work.")},
    ),
    (
        "Lydia Hamidi",
        "Plumber",
        "New shower mixer.",
        "Alger Centre",
        {"workers": ["Samir Ouali"], "hire": True, "review": (3, "Correct.")},
    ),
    (
        "Amine Benali",
        "Electrician",
        "A socket sparks in the living room.",
        "Kouba",
        {"pending": True},
    ),
]
# Every request is placed in Algiers centre, inside the 20 km radius of the workers.
REQUEST_POSITION = ("36.753800", "3.058900")


class ApiError(Exception):
    def __init__(self, status: int, method: str, path: str, body):
        message = body.get("message") if isinstance(body, dict) else None
        super().__init__(f"{method} {path} answered {status}: {message or body}")
        self.status = status


class RateLimited(Exception):
    """The proxy answered 429; wait says how long (its Retry-After, or 12 s)."""

    def __init__(self, retry_after: str | None):
        super().__init__("rate limited")
        try:
            self.wait = max(1.0, float(retry_after))
        except (TypeError, ValueError):
            self.wait = 12.0  # one login every 12 s is the limit of the proxy


class Api:
    """A tiny JSON client for the public API, with one token per call."""

    # Traefik limits the logins of one address (M5.5: 5 per minute, burst 5) and this script logs
    # in six accounts, so a 429 is expected: wait as long as Traefik says, then try again. A 429
    # never reached the service, so sending the same request again is safe.
    RATE_LIMIT_TRIES = 8

    def __init__(self, base: str, sleep=time.sleep):
        self.base = base.rstrip("/")
        self.sleep = sleep

    def call(self, method: str, path: str, token: str | None = None, data=None, files=None):
        for attempt in range(1, self.RATE_LIMIT_TRIES + 1):
            try:
                return self._call_once(method, path, token, data, files)
            except RateLimited as error:
                if attempt == self.RATE_LIMIT_TRIES:
                    raise ApiError(429, method, path, "still rate limited") from None
                log(f"rate limited on {path}: waiting {error.wait:g} s (try {attempt})")
                self.sleep(error.wait)

    def _call_once(self, method: str, path: str, token: str | None, data, files):
        headers = {"Accept": "application/json"}
        body = None
        if files is not None:
            body, content_type = multipart(data or {}, files)
            headers["Content-Type"] = content_type
        elif data is not None:
            body = json.dumps(data).encode()
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(
            f"{self.base}/{path.lstrip('/')}", data=body, method=method, headers=headers
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                raw = response.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as error:
            if error.code == 429:
                raise RateLimited(error.headers.get("Retry-After")) from None
            raw = error.read()
            try:
                answer = json.loads(raw)
            except ValueError:
                answer = raw.decode(errors="replace")[:200]
            raise ApiError(error.code, method, path, answer) from None

    def items(self, path: str, token: str) -> list:
        """Every item of a list, following the pages."""
        found, answer = [], self.call("GET", path, token)
        while True:
            if isinstance(answer, list):
                return found + answer
            found += answer.get("results", [])
            if not answer.get("next"):
                return found
            next_path = answer["next"].split("/api/v1/", 1)[-1]
            answer = self.call("GET", next_path, token)


def multipart(fields: dict, files: list[tuple[str, str, bytes]]) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in fields.items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        )
    for name, filename, content in files:
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
            f"Content-Type: image/png\r\n\r\n".encode() + content + b"\r\n"
        )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def png(color: tuple[int, int, int], width: int = 400, height: int = 300) -> bytes:
    """A real one-color PNG, made without Pillow."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    row = b"\x00" + bytes(color) * width
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(row * height, 9))
        + chunk(b"IEND", b"")
    )


def photos(prefix: str) -> list[tuple[str, str, bytes]]:
    return [("photos", f"{prefix}-{n}.png", png(color)) for n, color in enumerate(COLORS, 1)]


def log(message: str) -> None:
    print(f"  {message}")


# ---------------------------------------------------------------- accounts


def create_staff(command: str) -> None:
    name, phone = STAFF
    args = shlex.split(command) + ["--phone", phone, "--password", PASSWORD, "--full-name", name]
    result = subprocess.run(args, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise SystemExit(
            f"create_staff failed ({' '.join(args[:6])} ...):\n{result.stderr or result.stdout}\n"
            "Is the stack running? Or pass --skip-staff if the staff account exists already."
        )
    log(result.stdout.strip() or "staff account ready")


def sign_in(api: Api, name: str, phone: str, role: str | None) -> dict:
    """Log in, or register first. Returns {"token", "id", "name"}."""
    try:
        answer = api.call("POST", "auth/login", data={"identifier": phone, "password": PASSWORD})
        created = False
    except ApiError as error:
        if role is None or error.status not in (400, 401):
            raise
        answer = api.call(
            "POST",
            "auth/register",
            data={"full_name": name, "phone": phone, "password": PASSWORD, "role": role},
        )
        created = True
    token = answer["access"]
    me = api.call("GET", "me", token)
    log(f"{'registered' if created else 'exists    '} {me['roles']} {phone} {name}")
    return {"token": token, "id": me["id"], "name": name}


# ---------------------------------------------------------------- workers


def worker_profile(api: Api, worker: dict, trade_id: int, bio: str, lat: str, lng: str) -> None:
    try:
        api.call("GET", "workers/me/profile", worker["token"])
        return
    except ApiError as error:
        if error.status != 404:
            raise
    api.call(
        "POST",
        "workers/me/profile",
        worker["token"],
        data={
            "bio": bio,
            "base_latitude": lat,
            "base_longitude": lng,
            "search_radius_km": 20,
            "trade_ids": [trade_id],
        },
    )
    log(f"profile of {worker['name']} created")


def approved_post(api: Api, worker: dict, staff: dict, trade: str) -> None:
    title = f"{trade} work"
    post = next(
        (p for p in api.items("workers/me/posts", worker["token"]) if p["title"] == title), None
    )
    if post is None:
        post = api.call(
            "POST",
            "workers/me/posts",
            worker["token"],
            data={"title": title, "description": f"A finished {trade.lower()} job."},
            files=photos(trade.lower()),
        )
        log(f"post '{title}' of {worker['name']} created with 3 photos")
    if post["moderation_status"] == "pending":
        api.call("POST", f"staff/posts/{post['id']}/approve", staff["token"], data={})
        log(f"post '{title}' approved by staff")


# ---------------------------------------------------------------- requests


def job_request(
    api: Api, client: dict, staff: dict, trade_id: int, text: str, area: str, pending: bool
) -> dict:
    mine = api.items("requests/mine", client["token"])
    request = next((r for r in mine if r["description"] == text), None)
    if request is None:
        request = api.call(
            "POST",
            "requests",
            client["token"],
            data={
                "trade_id": trade_id,
                "description": text,
                "latitude": REQUEST_POSITION[0],
                "longitude": REQUEST_POSITION[1],
                "general_area": area,
            },
        )
        log(f"request '{text}' created by {client['name']}")
    if not pending and request["moderation_status"] == "pending":
        api.call("POST", f"staff/requests/{request['id']}/approve", staff["token"], data={})
        log(f"request '{text}' approved by staff")
    return api.call("GET", f"requests/{request['id']}", client["token"])


def apply(api: Api, request: dict, worker: dict) -> None:
    mine = api.items("applications/mine", worker["token"])
    if any(a["request_id"] == request["id"] for a in mine):
        return
    api.call("POST", f"requests/{request['id']}/apply", worker["token"], data={})
    log(f"{worker['name']} applied to request {request['id']}")


def hire(api: Api, request: dict, client: dict, worker: dict) -> None:
    if request["status"] != "open":
        return
    applicants = api.items(f"requests/{request['id']}/applications", client["token"])
    chosen = next(a for a in applicants if a["worker_user_id"] == worker["id"])
    api.call(
        "POST",
        f"requests/{request['id']}/confirm/{chosen['application_id']}",
        client["token"],
        data={},
    )
    log(f"{client['name']} confirmed {worker['name']} on request {request['id']}")


def complete_and_review(api: Api, request: dict, client: dict, rating: int, comment: str) -> None:
    request = api.call("GET", f"requests/{request['id']}", client["token"])
    if request["status"] == "worker_confirmed":
        api.call("POST", f"requests/{request['id']}/complete", client["token"], data={})
        log(f"request {request['id']} completed")
    try:
        api.call("GET", f"requests/{request['id']}/review", client["token"])
        return  # already reviewed
    except ApiError as error:
        if error.status != 404:
            raise
    api.call(
        "POST",
        f"requests/{request['id']}/review",
        client["token"],
        data={"rating": rating, "comment": comment},
    )
    log(f"request {request['id']} reviewed: {rating} stars")


# ---------------------------------------------------------------- main


def seed(api: Api, staff_command: str | None) -> None:
    print("Accounts")
    if staff_command:
        create_staff(staff_command)
    staff = sign_in(api, *STAFF, role=None)
    users = {name: sign_in(api, name, phone, "client") for name, phone in CLIENTS}
    users |= {name: sign_in(api, name, phone, "worker") for name, phone, *_ in WORKERS}

    trades = {t["name"]: t["id"] for t in api.items("trades", staff["token"])}

    print("Worker profiles and approved portfolio posts")
    for name, _, trade, bio, lat, lng in WORKERS:
        worker_profile(api, users[name], trades[trade], bio, lat, lng)
        approved_post(api, users[name], staff, trade)

    print("Requests in every state")
    for client_name, trade, text, area, plan in REQUESTS:
        client = users[client_name]
        request = job_request(
            api, client, staff, trades[trade], text, area, plan.get("pending", False)
        )
        workers = [users[name] for name in plan.get("workers", [])]
        for worker in workers:
            apply(api, request, worker)
        if plan.get("hire"):
            hire(api, request, client, workers[0])
        if plan.get("review"):
            complete_and_review(api, request, client, *plan["review"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fill an empty stack with the demo data.")
    parser.add_argument(
        "--api",
        default="http://localhost/api/v1",
        help="the API through Traefik (default: %(default)s)",
    )
    parser.add_argument(
        "--staff-command",
        default=STAFF_COMMAND,
        help="the create_staff command of the auth service (default: %(default)s)",
    )
    parser.add_argument(
        "--skip-staff", action="store_true", help="do not run create_staff (the account exists)"
    )
    args = parser.parse_args(argv)

    api = Api(args.api)
    try:
        seed(api, None if args.skip_staff else args.staff_command)
    except urllib.error.URLError as error:
        print(
            f"Cannot reach {args.api} ({error.reason}). Is the stack running (docker compose ps)?"
        )
        return 1
    except ApiError as error:
        print(f"Stopped: {error}")
        return 1

    print(f"\nDemo data ready. Password of every account: {PASSWORD}")
    print(f"  staff   {STAFF[1]}  {STAFF[0]}")
    for name, phone in CLIENTS:
        print(f"  client  {phone}  {name}")
    for name, phone, trade, *_ in WORKERS:
        print(f"  worker  {phone}  {name} ({trade.lower()})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
