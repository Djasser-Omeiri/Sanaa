"""Discovery on the running stack (task M5.4): two workers instances, one stopped, one
crashed, none.

jobs finds workers in Consul (sanaa_common.discovery). This script loads a page through
Traefik that makes jobs call workers (the applicants of Lydia's open request), and reads the
access log of each workers instance to see which one answered.

    docker compose up --build -d
    python scripts/seed_demo.py
    docker compose -f docker-compose.yml -f docs/proof/m5.4-two-workers.yml up -d --scale workers=2 workers
    python scripts/check_discovery.py

It stops and kills the workers containers on purpose, and starts them again at the end.
Only the standard library is used (and seed_demo.py, next to it).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import seed_demo  # next to this file

LYDIA = ("Lydia Hamidi", "0555100002")
MESSAGE = "The workers service is not available. Try again later."
PROFILES_CALL = "GET /internal/workers/profiles"
CACHE_SECONDS = 10  # how long jobs keeps a Consul answer (sanaa_common.discovery)


def docker(*args: str) -> str:
    return subprocess.run(["docker", *args], capture_output=True, text=True, check=False).stdout


def workers_containers() -> list[str]:
    ids = subprocess.run(
        ["docker", "compose", "ps", "-q", "workers"], capture_output=True, text=True, check=False
    ).stdout.split()
    return sorted(docker("inspect", "-f", "{{.Name}}", i).strip().lstrip("/") for i in ids)


def passing(consul: str) -> list[str]:
    url = f"{consul}/v1/health/service/workers?passing=true"
    with urllib.request.urlopen(url, timeout=5) as answer:
        return sorted(
            f"{e['Service']['Address']}:{e['Service']['Port']}" for e in json.load(answer)
        )


def wait_until(test, seconds: int = 60) -> bool:
    for _ in range(seconds):
        if test():
            return True
        time.sleep(1)
    return False


def since() -> str:
    """A docker logs --since time, to the nanosecond."""
    now = time.time()
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(now)) + f".{int(now % 1 * 1e9):09d}Z"


class Page:
    def __init__(self, api: str, token: str, request_id: int):
        self.url = f"{api}/requests/{request_id}/applications"
        self.token = token

    def load(self, times: int) -> list[tuple[int, str | None, float]]:
        results = []
        for _ in range(times):
            request = urllib.request.Request(
                self.url, headers={"Authorization": f"Bearer {self.token}"}
            )
            start = time.monotonic()
            try:
                with urllib.request.urlopen(request, timeout=15) as answer:
                    results.append((answer.status, None, time.monotonic() - start))
            except urllib.error.HTTPError as error:
                message = json.loads(error.read() or b"{}").get("message")
                results.append((error.code, message, time.monotonic() - start))
        return results


def report(title: str, results, start: str, containers: list[str]) -> dict:
    answers: dict[str, int] = {}
    for code, message, _ in results:
        key = f"{code}" + (f" {message}" if message else "")
        answers[key] = answers.get(key, 0) + 1
    calls = {
        name: docker("logs", "--since", start, name).count(PROFILES_CALL) for name in containers
    }
    slowest = max(seconds for *_, seconds in results)
    print(f"\n{title}")
    print(f"  answers: {answers}")
    if containers:
        print(f"  calls answered by each workers instance: {calls}")
    print(f"  slowest page: {slowest:.2f} s")
    return {"answers": answers, "calls": calls}


def run(api_url: str, consul: str) -> bool:
    containers = workers_containers()
    if len(containers) != 2:
        print(
            f"Found {len(containers)} workers container(s); start two first:\n"
            "  docker compose -f docker-compose.yml -f docs/proof/m5.4-two-workers.yml "
            "up -d --scale workers=2 workers"
        )
        return False
    first, second = containers
    if not wait_until(lambda: len(passing(consul)) == 2):
        print("Consul does not list two passing workers instances.")
        return False

    api = seed_demo.Api(api_url)
    lydia = seed_demo.sign_in(api, *LYDIA, role=None)
    request = next(
        (r for r in api.items("requests/mine", lydia["token"]) if r["status"] == "open"), None
    )
    if request is None:
        print("Lydia has no open request: run python scripts/seed_demo.py first.")
        return False
    page = Page(api_url, lydia["token"], request["id"])
    time.sleep(CACHE_SECONDS + 1)  # every jobs process forgets its older Consul answers
    print(f"Consul, passing workers: {passing(consul)}")
    ok = True
    try:
        # 1. Two instances: jobs uses them in turn.
        start = since()
        one = report("1. Two workers instances, 20 pages:", page.load(20), start, containers)
        ok &= one["answers"] == {"200": 20} and min(one["calls"].values()) >= 5

        # 2. One stopped cleanly (deregistered at once, M5.1); jobs still keeps it 10 s.
        docker("stop", second)
        print(f"\n  stopped {second}; Consul passing: {passing(consul)}")
        start = since()
        two = report("2. One stopped, 20 pages at once:", page.load(20), start, [first])
        ok &= two["answers"] == {"200": 20} and two["calls"][first] == 20

        # 3. Back to two, then one crashes (kill -9): Consul still lists it for a while.
        docker("start", second)
        wait_until(lambda: len(passing(consul)) == 2)
        page.load(6)  # every jobs process keeps an answer with both instances
        docker("kill", "-s", "KILL", first)
        print(f"\n  killed {first}; Consul passing right after: {passing(consul)}")
        start = since()
        three = report("3. One crashed, 20 pages at once:", page.load(20), start, [second])
        ok &= three["answers"] == {"200": 20} and three["calls"][second] == 20

        # 4. None: the page answers 503 with the message.
        docker("stop", second)
        wait_until(lambda: not passing(consul))
        print(f"\n  stopped {second} too; Consul passing: {passing(consul)}")
        four = report("4. No workers instance, 6 pages:", page.load(6), since(), [])
        ok &= four["answers"] == {f"503 {MESSAGE}": 6}
    finally:
        docker("start", first, second)
        print(f"\nStarted {first} and {second} again.")
    print("\nRESULT:", "OK" if ok else "FAILED (see above)")
    return ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--api", default="http://localhost/api/v1", help="Traefik's API address")
    parser.add_argument("--consul", default="http://localhost:8500", help="Consul's HTTP API")
    args = parser.parse_args(argv)
    return 0 if run(args.api.rstrip("/"), args.consul.rstrip("/")) else 1


if __name__ == "__main__":
    sys.exit(main())
