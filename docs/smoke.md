# The smoke script (M7.2)

`scripts/smoke.py` plays the whole story through the API, the same way the browser does,
and says in one run whether the platform works end to end. It goes through Traefik only, so
it tests what a user sees: the proxy rules, the service-to-service calls, RabbitMQ and the
consumers.

## What it checks

| # | Step | Checked |
|---|------|---------|
| 1 | Register a client and a worker | random names and phones (`0555` + 6 digits), a token comes back |
| 2 | Log in (client, worker, staff) | `/me` gives each account its role; the staff account is really staff |
| 3 | Trades from `GET /trades` | at least one trade (Plumber if it exists) |
| 4 | The worker creates a profile | base in Algiers, 20 km, the trade of step 3 |
| 5 | The worker posts 3 photos | the post has 3 photos and waits for moderation |
| 6 | Staff approve the post | the post is approved |
| 7 | The client posts a request with a photo | about 1 km from the worker |
| 8 | Staff approve the request | the request is approved |
| 9 | The worker sees it nearby | the request is in `requests/nearby` |
| 10 | The worker applies | |
| 11 | The client sees the applicant | the worker's phone and a portfolio of 3 photos |
| 12 | The client confirms the worker | |
| 13 | The client's notification | `application.created` for this request (waits up to 20 s) |
| 14 | The worker's notification | `application.confirmed` (waits up to 20 s) |
| 15 | The client completes the job | |
| 16 | The worker's completion notification | `request.completed` (waits up to 20 s) |
| 17 | The client reviews the worker | 4 stars |
| 18 | The worker's score changes | score 4.0 from 1 review on the public profile (waits up to 20 s) |
| 19 | Photo links | a post photo and a request photo come back as images; the same link with one character changed gives 404 |

Each step prints `PASS` or `FAIL` with its time. The script stops at the first failure,
prints a summary table and exits with code 1 (0 when every step passed). Steps 13, 14, 16 and
18 wait because the events go through RabbitMQ, so they are not instant.

## Before you run it

1. The stack runs (on your PC: `docker compose up`; on the servers: the 5 PCs are up).
2. A staff account exists. The demo one comes from `python scripts/seed_demo.py`. Or make
   one on the auth machine (S2 on the servers):

       docker compose exec auth python manage.py create_staff --phone 0555100000 --password "Demo-Pass-2026" --full-name "Demo Staff"

Each run makes a new client and a new worker, so the script can run many times; it does not
change or delete the demo data.

## Run it

From the repository root, with Python 3.11 or newer (no package to install):

    python scripts/smoke.py --base http://localhost                 # your PC
    python scripts/smoke.py --base http://s1-infra                  # the servers, from any PC of the team
    python scripts/smoke.py --base http://localhost --quick         # skips steps 13, 14, 16, 18

Options:

| Option | Default | What |
|--------|---------|------|
| `--base` | `http://localhost` | the Traefik address |
| `--staff-phone` | `0555100000` | the staff account (SANAA logs in by phone) |
| `--staff-password` | `Demo-Pass-2026` | its password; give it when your staff account has another one |
| `--quick` | off | skip the 4 waiting steps (for a quick check, or a CI job on a local stack) |

## Notes

- Standard library only: it reuses the API client of `scripts/seed_demo.py` (the plan said
  `requests`; the client of M3.6 already does JSON, photo uploads and the waits).
- Login is limited to 5 a minute per address (M5.5). One run logs in 3 times; if you run it
  several times in a row, it waits by itself (`rate limited on auth/login: waiting ... s`).
- `--quick` is not used by CI yet: no workflow starts the whole stack.
- Tests of the script itself (no stack needed): `python -m pytest -q -p no:django scripts/tests/test_smoke.py`.

## Checked on the local stack (2026-12-15)

| Run | Result |
|-----|--------|
| Full run | 19 PASS, about 5 s |
| `--quick` | 15 PASS, 4 SKIP |
| `notifications-consumer` stopped | FAIL at step 13 after 20 s ("nothing after 20 s"), exit 1 |
| `workers` stopped | FAIL at step 3 (`GET trades answered 404`: Traefik has no workers instance), exit 1 |
| Services started again | 19 PASS |

## Checked on the servers (2026-12-15)

Run with `python3 scripts/smoke.py --base http://s1-infra`, from the PCs of the team.

| From | Result |
|------|--------|
| S3 (Kamel) | 19 PASS |
| S2 (Salah) | 5 PASS, then FAIL at "Staff approve the post" after 0.2 s: "Remote end closed connection without response" (no HTTP answer) |

The Traefik access log on S1 explains the failure on S2: the request reached workers-2 on S3,
which answered 200 in 133 ms (post 9 was approved), but Traefik logged 0 bytes of body. The
answer was lost between workers-2 (S3) and Traefik (S1), so Traefik closed the connection
without an answer. Not a timeout and not the PC that ran the script; still being checked
(the workers-2 logs on S3, and how often it happens).
