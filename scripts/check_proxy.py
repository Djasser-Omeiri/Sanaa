"""Check the proxy rules of task M5.5 against a running stack (standard library only).

    python scripts/check_proxy.py                      # http://localhost, origin :5173
    python scripts/check_proxy.py --base http://<S1>   # on the servers (M6.4, M7.1)

It checks, through Traefik only:
  1. a CORS preflight from the React origin is allowed;
  2. a CORS preflight from another origin is refused (no Access-Control-Allow-Origin);
  3. the security headers are on the responses;
  4. /internal/... matches no router (404);
  5. the sixth login in a minute answers 429 (it sends wrong passwords: no account is needed).

Step 5 uses the login budget of this address for one minute: wait a minute before logging in
again, or before running scripts/seed_demo.py (which waits by itself).
Exit code 0 when every check passes, 1 otherwise.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request

OTHER_ORIGIN = "http://evil.example"
LOGIN_ATTEMPTS = 6  # the limit is 5 per minute with a burst of 5


def request(method: str, url: str, headers: dict | None = None, data: dict | None = None):
    """Send one request; return (status, headers). Errors are answers too."""
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    if body is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=10) as answer:
            return answer.status, answer.headers
    except urllib.error.HTTPError as error:
        return error.code, error.headers


def preflight(base: str, origin: str):
    return request(
        "OPTIONS",
        f"{base}/api/v1/trades",
        {
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )


def check_cors_allowed(base: str, origin: str) -> tuple[bool, str]:
    status, headers = preflight(base, origin)
    allowed = headers.get("Access-Control-Allow-Origin")
    return allowed == origin, f"{status}, Access-Control-Allow-Origin: {allowed}"


def check_cors_refused(base: str) -> tuple[bool, str]:
    status, headers = preflight(base, OTHER_ORIGIN)
    allowed = headers.get("Access-Control-Allow-Origin")
    return allowed is None, f"{status}, Access-Control-Allow-Origin: {allowed}"


def check_security_headers(base: str) -> tuple[bool, str]:
    _, headers = request("GET", f"{base}/api/v1/trades")
    nosniff = headers.get("X-Content-Type-Options")
    referrer = headers.get("Referrer-Policy")
    return (
        nosniff == "nosniff" and bool(referrer),
        f"X-Content-Type-Options: {nosniff}, Referrer-Policy: {referrer}",
    )


def check_internal_closed(base: str) -> tuple[bool, str]:
    status, _ = request("GET", f"{base}/internal/users?ids=1")
    return status == 404, f"{status}"


def check_login_rate_limit(base: str) -> tuple[bool, str]:
    statuses = []
    for number in range(1, LOGIN_ATTEMPTS + 1):
        status, _ = request(
            "POST",
            f"{base}/api/v1/auth/login",
            data={"identifier": "0000000000", "password": f"wrong-{number}"},
        )
        statuses.append(status)
    # The first five reach auth (a wrong password: 400 or 401); the sixth is stopped by Traefik.
    passed = 429 not in statuses[:-1] and statuses[-1] == 429
    return passed, " ".join(str(status) for status in statuses)


TITLES = [
    "CORS preflight from the React origin is allowed",
    "CORS preflight from another origin is refused",
    "Security headers on the responses",
    "/internal/users from outside answers 404",
    "The sixth login in a minute answers 429",
]


def run(base: str, origin: str) -> bool:
    functions = [
        lambda: check_cors_allowed(base, origin),
        lambda: check_cors_refused(base),
        lambda: check_security_headers(base),
        lambda: check_internal_closed(base),
        lambda: check_login_rate_limit(base),
    ]
    every = True
    for title, check in zip(TITLES, functions, strict=True):
        try:
            passed, detail = check()
        except OSError as error:  # the stack is not running, a wrong address...
            passed, detail = False, f"cannot reach {base}: {error}"
        every = every and passed
        print(f"{'PASS' if passed else 'FAIL'}  {title}  ({detail})")
    print("All proxy rules hold." if every else "Some proxy rules do not hold.")
    return every


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="http://localhost", help="the Traefik address")
    parser.add_argument(
        "--origin",
        default="http://localhost:5173",
        help="an origin listed in ALLOWED_ORIGINS (default: the npm run dev address)",
    )
    args = parser.parse_args(argv)
    return 0 if run(args.base.rstrip("/"), args.origin) else 1


if __name__ == "__main__":
    sys.exit(main())
