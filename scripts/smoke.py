"""The smoke script (task M7.2): the whole story through the API, against any address.

    python scripts/smoke.py --base http://localhost              # the local stack
    python scripts/smoke.py --base http://s1-infra               # the servers
    python scripts/smoke.py --base http://localhost --quick      # CI: no polling steps

Each step prints PASS or FAIL with its time. The script stops at the first failure (exit
code 1) and ends with a summary table. It creates a new client and a new worker each run
(random phone numbers), so it can run again and again; the staff account must exist
(`create_staff` of auth, docs/smoke.md).

Standard library only: it reuses the API client of scripts/seed_demo.py (JSON and photo
uploads, and a wait when the login rate limit of Traefik answers 429).
"""

from __future__ import annotations

import argparse
import random
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import seed_demo
from seed_demo import Api, ApiError

PASSWORD = "Smoke-Pass-2026"
WORKER_POSITION = ("36.753800", "3.058900")  # Algiers
REQUEST_POSITION = ("36.760000", "3.065000")  # about 1 km away: inside the worker's 20 km
POLL_SECONDS = 20
RATING = 4


class StepFailed(Exception):
    """A step's check did not hold; the message says what was seen."""


class Smoke:
    def __init__(self, base: str, staff_phone: str, staff_password: str, quick: bool):
        self.base = base.rstrip("/")
        self.api = Api(f"{self.base}/api/v1")
        self.staff_phone, self.staff_password = staff_phone, staff_password
        self.quick = quick
        self.results: list[tuple[str, str, float, str]] = []  # step, PASS/FAIL/SKIP, s, note
        self.state: dict = {}

    # ------------------------------------------------------------ the runner

    def step(self, title: str, action: Callable[[], str | None], polling: bool = False) -> None:
        if polling and self.quick:
            self.results.append((title, "SKIP", 0.0, "--quick"))
            print(f"SKIP  {title}  (--quick)")
            return
        start = time.monotonic()
        try:
            note = action() or ""
        except (StepFailed, ApiError, OSError, KeyError, ValueError) as error:
            took = time.monotonic() - start
            self.results.append((title, "FAIL", took, str(error)))
            print(f"FAIL  {title}  ({took:.1f} s): {error}")
            raise
        took = time.monotonic() - start
        self.results.append((title, "PASS", took, note))
        print(f"PASS  {title}  ({took:.1f} s){'  ' + note if note else ''}")

    def poll(self, check: Callable[[], str | None], what: str) -> str:
        """Run check until it returns a note (not None), for at most POLL_SECONDS."""
        deadline = time.monotonic() + POLL_SECONDS
        while True:
            note = check()
            if note is not None:
                return note
            if time.monotonic() > deadline:
                raise StepFailed(f"{what}: nothing after {POLL_SECONDS} s")
            time.sleep(1)

    # ------------------------------------------------------------ the steps

    def trades(self) -> str:
        found = self.api.call("GET", "trades", self.state["worker"]["token"])
        trades = found if isinstance(found, list) else found.get("results", [])
        if not trades:
            raise StepFailed("GET /trades returned no trade")
        trade = next((t for t in trades if t["name"] == "Plumber"), trades[0])
        self.state["trade"] = trade
        return f"trade {trade['name']} (id {trade['id']})"

    def register(self) -> str:
        tag = random.randint(100000, 999999)
        for role in ("client", "worker"):
            phone = f"0555{random.randint(100000, 999999)}"
            answer = self.api.call(
                "POST",
                "auth/register",
                data={
                    "full_name": f"Smoke {role.title()} {tag}",
                    "phone": phone,
                    "password": PASSWORD,
                    "role": role,
                },
            )
            if "access" not in answer:
                raise StepFailed(f"no token after registering the {role}")
            self.state[role] = {"phone": phone, "name": f"Smoke {role.title()} {tag}"}
        return f"client {self.state['client']['phone']}, worker {self.state['worker']['phone']}"

    def log_in(self) -> str:
        for role in ("client", "worker"):
            user = self.state[role]
            answer = self.api.call(
                "POST", "auth/login", data={"identifier": user["phone"], "password": PASSWORD}
            )
            user["token"] = answer["access"]
            me = self.api.call("GET", "me", user["token"])
            if role not in me["roles"]:
                raise StepFailed(f"the {role} logged in without the {role} role: {me['roles']}")
            user["id"] = me["id"]
        staff = self.api.call(
            "POST",
            "auth/login",
            data={"identifier": self.staff_phone, "password": self.staff_password},
        )
        self.state["staff"] = staff["access"]
        if "staff" not in self.api.call("GET", "me", self.state["staff"])["roles"]:
            raise StepFailed(f"{self.staff_phone} is not a staff account")
        return "client, worker and staff"

    def profile(self) -> str:
        worker = self.state["worker"]
        profile = self.api.call(
            "POST",
            "workers/me/profile",
            worker["token"],
            data={
                "bio": "Smoke test worker.",
                "base_latitude": WORKER_POSITION[0],
                "base_longitude": WORKER_POSITION[1],
                "search_radius_km": 20,
                "trade_ids": [self.state["trade"]["id"]],
            },
        )
        worker["profile_id"] = profile["id"]
        return f"profile {profile['id']}"

    def post(self) -> str:
        post = self.api.call(
            "POST",
            "workers/me/posts",
            self.state["worker"]["token"],
            data={"title": "Smoke post", "description": "A finished job, by the smoke test."},
            files=seed_demo.photos("smoke-post"),
        )
        if len(post["photos"]) != 3 or post["moderation_status"] != "pending":
            raise StepFailed(f"{len(post['photos'])} photos, {post['moderation_status']}")
        self.state["post"] = post
        return f"post {post['id']} with 3 photos, pending"

    def approve_post(self) -> str:
        post_id = self.state["post"]["id"]
        self.api.call("POST", f"staff/posts/{post_id}/approve", self.state["staff"], data={})
        posts = self.api.items("workers/me/posts", self.state["worker"]["token"])
        status = next(p for p in posts if p["id"] == post_id)["moderation_status"]
        if status != "approved":
            raise StepFailed(f"the post is {status}")
        return f"post {post_id} approved"

    def request(self) -> str:
        request = self.api.call(
            "POST",
            "requests",
            self.state["client"]["token"],
            data={
                "trade_id": self.state["trade"]["id"],
                "description": f"Smoke test request {random.randint(1000, 9999)}",
                "latitude": REQUEST_POSITION[0],
                "longitude": REQUEST_POSITION[1],
                "general_area": "Bab Ezzouar",
            },
            files=[("photos", "smoke-request.png", seed_demo.png((200, 120, 40)))],
        )
        self.state["request"] = request
        return f"request {request['id']} with a photo, {request['moderation_status']}"

    def approve_request(self) -> str:
        request_id = self.state["request"]["id"]
        self.api.call("POST", f"staff/requests/{request_id}/approve", self.state["staff"], data={})
        detail = self.api.call("GET", f"requests/{request_id}", self.state["client"]["token"])
        if detail["moderation_status"] != "approved":
            raise StepFailed(f"the request is {detail['moderation_status']}")
        self.state["request"] = detail
        return f"request {request_id} approved"

    def nearby(self) -> str:
        request_id = self.state["request"]["id"]
        nearby = self.api.items("requests/nearby", self.state["worker"]["token"])
        if not any(r["id"] == request_id for r in nearby):
            raise StepFailed(f"request {request_id} is not in the worker's nearby requests")
        return f"{len(nearby)} nearby request(s), ours included"

    def apply(self) -> str:
        request_id = self.state["request"]["id"]
        self.api.call(
            "POST", f"requests/{request_id}/apply", self.state["worker"]["token"], data={}
        )
        return f"applied to request {request_id}"

    def applicant(self) -> str:
        request_id = self.state["request"]["id"]
        applicants = self.api.items(
            f"requests/{request_id}/applications", self.state["client"]["token"]
        )
        mine = [a for a in applicants if a["worker_user_id"] == self.state["worker"]["id"]]
        if not mine:
            raise StepFailed("our worker is not among the applicants")
        applicant = mine[0]
        if applicant["phone"] != self.state["worker"]["phone"]:
            raise StepFailed(f"phone shown: {applicant['phone']!r}")
        photos = sum(len(post["photos"]) for post in applicant["portfolio"])
        if photos < 3:
            raise StepFailed(f"the portfolio shows {photos} photo(s)")
        self.state["application_id"] = applicant["application_id"]
        return f"with phone and a portfolio of {photos} photos"

    def confirm(self) -> str:
        request_id = self.state["request"]["id"]
        self.api.call(
            "POST",
            f"requests/{request_id}/confirm/{self.state['application_id']}",
            self.state["client"]["token"],
            data={},
        )
        return f"worker confirmed on request {request_id}"

    def notified(self, role: str, kind: str) -> Callable[[], str]:
        def check() -> str:
            request_id = self.state["request"]["id"]

            def found() -> str | None:
                items = self.api.items("notifications", self.state[role]["token"])
                hits = [
                    n
                    for n in items
                    if n["kind"] == kind and n["data"].get("request_id") == request_id
                ]
                return f"{kind} for request {request_id}" if hits else None

            return self.poll(found, f"the {role}'s {kind} notification")

        return check

    def complete(self) -> str:
        request_id = self.state["request"]["id"]
        self.api.call(
            "POST", f"requests/{request_id}/complete", self.state["client"]["token"], data={}
        )
        return f"request {request_id} completed"

    def review(self) -> str:
        request_id = self.state["request"]["id"]
        self.api.call(
            "POST",
            f"requests/{request_id}/review",
            self.state["client"]["token"],
            data={"rating": RATING, "comment": "Smoke test review."},
        )
        return f"{RATING} stars"

    def score(self) -> str:
        profile_id = self.state["worker"]["profile_id"]

        def changed() -> str | None:
            public = self.api.call("GET", f"workers/{profile_id}", self.state["client"]["token"])
            if public["review_count"] == 1 and float(public["score"] or 0) == RATING:
                return f"score {public['score']} from {public['review_count']} review"
            return None

        return self.poll(changed, "the worker's new score")

    def photo_links(self) -> str:
        post_link = self.state["post"]["photos"][0]["image"]
        detail = self.api.call(
            "GET", f"requests/{self.state['request']['id']}", self.state["client"]["token"]
        )
        if not detail["photos"]:
            raise StepFailed("the request has no photo link")
        request_link = detail["photos"][0]["image"]
        for what, link in (("post", post_link), ("request", request_link)):
            status, kind = self.fetch(link)
            if status != 200 or not kind.startswith("image/"):
                raise StepFailed(f"the {what} photo answered {status} {kind}")
            changed = link[:-1] + ("A" if link[-1] != "A" else "B")
            status, _ = self.fetch(changed)
            if status != 404:
                raise StepFailed(f"a changed {what} photo link answered {status}, not 404")
        return "post and request photos are images; changed links give 404"

    def fetch(self, link: str) -> tuple[int, str]:
        url = link if link.startswith("http") else f"{self.base}{link}"
        try:
            with urllib.request.urlopen(url, timeout=30) as answer:
                answer.read()
                return answer.status, answer.headers.get("Content-Type", "")
        except urllib.error.HTTPError as error:
            return error.code, error.headers.get("Content-Type", "")

    # ------------------------------------------------------------ the story

    def run(self) -> bool:
        steps = [
            ("Register a client and a worker", self.register, False),
            ("Log in (client, worker, staff)", self.log_in, False),
            ("Trades from GET /trades", self.trades, False),
            ("The worker creates a profile", self.profile, False),
            ("The worker posts 3 photos", self.post, False),
            ("Staff approve the post", self.approve_post, False),
            ("The client posts a request with a photo", self.request, False),
            ("Staff approve the request", self.approve_request, False),
            ("The worker sees it nearby", self.nearby, False),
            ("The worker applies", self.apply, False),
            ("The client sees the applicant", self.applicant, False),
            ("The client confirms the worker", self.confirm, False),
            ("The client's notification", self.notified("client", "application.created"), True),
            ("The worker's notification", self.notified("worker", "application.confirmed"), True),
            ("The client completes the job", self.complete, False),
            (
                "The worker's completion notification",
                self.notified("worker", "request.completed"),
                True,
            ),
            ("The client reviews the worker", self.review, False),
            ("The worker's score changes", self.score, True),
            ("Photo links (and changed links)", self.photo_links, False),
        ]
        try:
            for title, action, polling in steps:
                self.step(title, action, polling)
        except (StepFailed, ApiError, OSError, KeyError, ValueError):
            return False
        return True

    def summary(self, passed: bool) -> None:
        width = max(len(title) for title, *_ in self.results)
        print()
        print(f"{'Step':<{width}}  Result  Time")
        print(f"{'-' * width}  ------  ------")
        for title, result, took, _ in self.results:
            print(f"{title:<{width}}  {result:<6}  {took:5.1f} s")
        total = sum(took for _, _, took, _ in self.results)
        print(f"{'-' * width}  ------  ------")
        verdict = "every step passed" if passed else "stopped at the first failure"
        print(f"{len(self.results)} step(s), {total:.1f} s: {verdict}.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="http://localhost", help="the Traefik address")
    parser.add_argument("--staff-phone", default=seed_demo.STAFF[1], help="the staff account")
    parser.add_argument("--staff-password", default=seed_demo.PASSWORD)
    parser.add_argument("--quick", action="store_true", help="skip the polling steps (CI)")
    args = parser.parse_args(argv)
    smoke = Smoke(args.base, args.staff_phone, args.staff_password, args.quick)
    passed = smoke.run()
    smoke.summary(passed)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
