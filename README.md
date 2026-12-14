# SANAA (صنعة)

[![CI jobs](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-jobs.yml/badge.svg)](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-jobs.yml)
[![CI notifications](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-notifications.yml/badge.svg)](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-notifications.yml)
[![CI auth](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-auth.yml/badge.svg)](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-auth.yml)
[![CI workers](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-workers.yml/badge.svg)](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-workers.yml)
[![CI frontend](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-frontend.yml/badge.svg)](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-frontend.yml)

A marketplace that connects clients with local manual workers (plumbers, electricians, painters...).
A client posts a request, workers nearby apply, the client picks one, the job is done and the client
leaves a review that updates the worker's score.

Stack: Django 6 + Django REST Framework + JWT (the services), PostgreSQL, React + Vite (frontend), Docker Compose.

The GP project (the modular monolith) is frozen in the tag `v1.0-monolith`. It is now being
split into four services (auth, workers, jobs, notifications) behind Traefik, with RabbitMQ
and Consul. The auth service runs from `services/auth` (M3.1), the workers service from
`services/workers` (M3.2), the jobs service from `services/jobs` (M3.3) and the notifications
service from `services/notifications` (M4.2).

## Roles
- **Client** posts requests (with photos and a position), sees the applicants, confirms one worker, marks the job completed, reviews the worker.
- **Worker** builds a profile and a portfolio, finds open requests nearby, applies.
- **Staff** approves or rejects the portfolio posts of workers.

## Run it on your machine
1. Install Docker Desktop and Git.
2. `git clone <repository url>` then `cd sanaa`
3. Copy `.env.example` to `.env` (`Copy-Item .env.example .env` on Windows, `cp` on Linux or macOS),
   then replace every `change-me` value (see "The local stack" below).
4. Make the token keys once (see "The RS256 keys" below): `python scripts/make_jwt_keys.py`
5. `docker compose up --build` (from the repository root). Wait until `docker compose ps` shows
   every container healthy: each service migrates its own database at start.
6. Demo data: `python scripts/seed_demo.py` fills the empty stack through the API (see
   "Demo accounts" below). Or register in the app, and make a staff account with
   `docker compose exec auth python manage.py create_staff --phone ... --password "..." --full-name "..."`.
7. API documentation: http://localhost:8001/api/docs/ (auth), http://localhost:8003/api/docs/
   (jobs) and http://localhost:8004/api/docs/ (notifications). workers has no host port since
   M5.3 (two instances can run), so its documentation is not published on the PC.
8. Open the React app at http://localhost: the `frontend` container serves it behind Traefik
   (task M5.2), and it calls the API of the same address (`/api/v1`), so it needs no setting.
   To work on the frontend with hot reload instead: `cd frontend`, `npm install`, create
   `frontend/.env.local` with `VITE_API_URL=http://localhost/api/v1` and
   `VITE_USE_MOCK_AUTH=false`, then `npm run dev` and open http://localhost:5173.

### The local stack
`docker compose up` starts the whole infrastructure of the microservices on one machine
(task M2.3). Traefik sends `/api/v1/auth/*` and `/api/v1/me` to auth; `/api/v1/trades`,
`/api/v1/workers/...` (except `/api/v1/workers/{id}/reviews`), `/api/v1/staff/posts/...` and
`/api/v1/photos/post/...` to workers; `/api/v1/requests/...`, `/api/v1/applications/mine`,
`/api/v1/staff/requests/...`, `/api/v1/workers/{id}/reviews` and `/api/v1/photos/request/...`
to jobs; `/api/v1/notifications...` to notifications; and every other path, except `/api/...`
and `/internal...`, to the React app. These routes are not written in any Traefik file: each
service registers them in Consul as tags (`ROUTER_RULE` and `EXTRA_TAGS` in
`docker-compose.yml`, M5.1), and Traefik reads the Consul catalog (M5.2). Only instances whose
health check passes get traffic. An unknown `/api/...` path or any `/internal...` path gets a
404.

### Proxy rules (M5.5)
The security rules in front of the services are in one place, Traefik
(`infra/traefik/dynamic.yml`, details in `infra/traefik/README.md`):

- **CORS** is answered by Traefik, for the origins of `ALLOWED_ORIGINS` only (default
  `http://localhost:5173`, the `npm run dev` address). The app opened at http://localhost is on
  the same origin as the API and needs no CORS. The services have no CORS code any more.
- **Login rate limit:** 5 logins per minute from one address, burst 5; the sixth gets 429.
  `scripts/seed_demo.py` waits by itself when it is limited.
- **Security headers** on every response: `X-Content-Type-Options: nosniff` and
  `Referrer-Policy: strict-origin-when-cross-origin`.
- **`/internal/...`** matches no router: 404 from outside.

Check them all against a running stack: `python scripts/check_proxy.py` (another address:
`--base http://<server>`). It uses the login budget of your address for a minute.

### Security checklist (M7.1)
`docs/security.md` lists every point of the security checklist with the test or the command
that proves it, the known limits and the dependency audit. The live part runs with
`python scripts/check_security.py` (after `seed_demo.py`); it changes no data.

### Smoke test (M7.2)
`python scripts/smoke.py --base http://localhost` plays the whole story through Traefik (sign-up,
post, request, apply, confirm, notifications, review, score, photo links) and prints PASS or
FAIL for each step; it stops at the first failure with exit code 1. `--quick` skips the steps
that wait for RabbitMQ. On the servers: `--base http://s1-infra`. See `docs/smoke.md`.

| Container | Image (pinned) | Address on your PC | What |
|---|---|---|---|
| `traefik` | `traefik:v3.8.2` | http://localhost (API: `/api/v1/...`) | the entry point; must stay on Traefik **v3** |
| | | http://localhost:8081/dashboard/ | Traefik dashboard: the routers and services |
| `consul` | `hashicorp/consul:2.1.1` | http://localhost:8500 | Consul page: the registered services (M5.1), and the React app from `infra/consul/frontend.json` |
| `frontend` | built from `frontend` (`node:24.12.0-alpine`, then `nginx:1.29.4-alpine`) | http://localhost (through Traefik only) | the React app as static files (M5.2) |
| `rabbitmq` | `rabbitmq:4.4.1-management` | http://localhost:15672 | RabbitMQ page (log in with `RABBITMQ_USER` / `RABBITMQ_PASSWORD`); AMQP on 5672 |
| `auth` | built from `services/auth` | http://localhost:8001 | the auth service (API docs: `/api/docs/`) |
| `workers` | built from `services/workers` | none (reached through Traefik; two instances can run, M5.3) | the workers service (API docs: `/api/docs/`); portfolio photos in the `workers-media` volume |
| `jobs` | built from `services/jobs` | http://localhost:8003 | the jobs service: requests, applications, reviews (API docs: `/api/docs/`); request photos in the `jobs-media` volume |
| `outbox` | the `jobs` image | none (no port) | sends the events that jobs saved in `jobs-db` to RabbitMQ (`publish_outbox`, M4.1) |
| `notifications` | built from `services/notifications` | http://localhost:8004 | the notifications service: the connected user's notifications, unread count and read actions (API docs: `/api/docs/`) |
| `notifications-consumer` | the `notifications` image | none (no port) | stores the event of `notifications.q` in `notifications-db` (`consume_events`, M4.2) |
| `workers-consumer` | the `workers` image | none (no port) | updates a worker score from `review.created` in `workers.q` (`consume_events`, M4.6) |
| `auth-db` | `postgres:16.16` | not published | the auth service's database (the only users table) |
| `workers-db` | `postgres:16.16` | not published | the workers service's database (trades, profiles, posts) |
| `jobs-db` | `postgres:16.16` | not published | the jobs service's database (requests, applications, reviews) |
| `notifications-db` | `postgres:16.16` | not published | the notifications service's database (notifications, processed events) |

RabbitMQ loads `infra/rabbitmq/definitions.json` at startup: the `sanaa` user and virtual
host (the default `guest` user does not exist), the topic exchange `sanaa.events`, the
fanout exchange `sanaa.dlx`, and the quorum queues `notifications.q`, `workers.q` and
`dead.q`. They exist before any service runs, so an event published early waits in its
queue.

How jobs sends its events (M4.1, details in `services/jobs/README.md`): an action saves its
event in the `jobs_outboxevent` table of `jobs-db`, in the same transaction as the change, and
the `outbox` container sends the unsent rows to `sanaa.events`. If RabbitMQ is stopped, the
site keeps working and the events wait; they go out when RabbitMQ is back. Follow it with
`docker compose logs -f outbox`. The `notifications-consumer` reads `notifications.q` and the `workers-consumer` reads `workers.q` to update scores (M4.6), and
stores one notification per right user (M4.2, details in `services/notifications/README.md`);
a repeated `event_id` is ignored. The notifications API (M4.3) is behind Traefik at
`/api/v1/notifications`; each token reads and marks only its own notifications.

The variables of `.env` (copy `.env.example`; never commit `.env`):

| Variable | Used by | Meaning |
|---|---|---|
| `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS` | the services | Django settings (compose adds each service name to its hosts) |
| `INTERNAL_SERVICE_TOKEN` | the services | secret for calls between services (M1.1) |
| `RABBITMQ_USER`, `RABBITMQ_PASSWORD` | rabbitmq | the RabbitMQ user (letters, digits, `-` and `_` only) |
| `RABBITMQ_URL` | outbox (M4.1), notifications-consumer (M4.2) | `amqp://<user>:<password>@rabbitmq:5672/sanaa` (the APIs themselves never use it) |
| `CONSUL_HOST` | the services | where the services register (M5.1) and find each other by name (M5.4) |
| `SERVICE_URLS` | jobs, workers | only outside Docker without Consul (empty `CONSUL_HOST`): `auth=<url>,workers=<url>` |
| `AUTH_DB_PASSWORD`, `WORKERS_DB_PASSWORD`, `JOBS_DB_PASSWORD`, `NOTIFICATIONS_DB_PASSWORD` | the four service databases | each database's password (user and database are named after the service) |

If a variable is missing, `docker compose up` stops at once and names it.

### The RS256 keys (M3.1)
The auth service signs every token with a private key; every other service checks the
signature with the public key alone, without calling auth. Make the pair once, from the
repository root (Python with the `cryptography` package, which every service installs):

    python scripts/make_jwt_keys.py

It writes `infra/keys/jwt_private.pem` and `infra/keys/jwt_public.pem`. `docker-compose.yml`
gives both to the `auth` container and **only the public key** to the others (as secrets,
under `/run/secrets/`). If a file is missing, `docker compose up` stops and names it.
The same pair with openssl (Git Bash):
`openssl genpkey -algorithm RSA -out infra/keys/jwt_private.pem -pkeyopt rsa_keygen_bits:2048`
then `openssl rsa -pubout -in infra/keys/jwt_private.pem -out infra/keys/jwt_public.pem`.

**Never commit, send or paste these files** (`.gitignore` refuses them). Each developer makes
their own pair for the local stack; the servers get the team's pair from Djasser (M6.2).
The tests never need them: they use the public test keys of `sanaa_common.testing`.

### Demo accounts
`python scripts/seed_demo.py` (task M3.6), from the repository root while the stack runs, fills
an empty stack through the public API, like the React app: it runs `create_staff` on auth, then
registers the accounts, creates the worker profiles and the portfolio posts (approved by the
staff), and seven requests in every state. Running it twice changes nothing. It needs only
Python (no virtual environment). Another address: `--api http://<server>/api/v1`.

The password of every account is `Demo-Pass-2026`.

| Role | Phone | Name |
|---|---|---|
| staff | 0555100000 | Demo Staff |
| client | 0555100001 | Amine Benali |
| client | 0555100002 | Lydia Hamidi |
| worker | 0555100011 | Karim Mansouri (plumber, score 4.5) |
| worker | 0555100012 | Yacine Boudiaf (electrician) |
| worker | 0555100013 | Samir Ouali (plumber, score 3.0) |

The requests: one open, one open with two applicants, one with a confirmed worker, three
completed and reviewed, and one still waiting for the staff (request moderation).
There is no admin page: other changes to users are made from the terminal (see
`services/auth/README.md`).

**After pulling M3.1**, the old users of the monolith's database are not moved to auth: start
from empty databases with `docker compose down -v`, then follow the steps above again.
**After pulling M3.2**, the same: the profiles and posts are not moved to workers-db, so run
`docker compose down -v` and `docker compose up --build -d` again.
**After pulling M3.3**, the same: the requests, applications and reviews are not moved to
jobs-db, so run `docker compose down -v` and `docker compose up --build -d` again.

## Tests and checks
Run them from the `services/jobs` folder (or with `docker compose exec jobs ...`), and the same
list from `services/auth`, `services/workers` and `services/notifications` (or with
`docker compose exec auth ...`, `docker compose exec workers ...`,
`docker compose exec notifications ...`). The tests need PostgreSQL.
Outside Docker, install the shared library once in your virtual environment, from the
repository root: `pip install -e libs/sanaa_common` (Docker does it by itself).

    python -m pytest -q          # unit tests, end-to-end tests of the main flow, privacy tests
    ruff check .
    black --check .
    lint-imports                 # the layer and module rules
    python manage.py makemigrations --check --dry-run

The boundaries between the services (M3.4), from the repository root:

    python scripts/check_boundaries.py               # imports, tables, migrations, databases
    python scripts/check_boundaries.py --service jobs --migrations   # + showmigrations (needs the database)

The shared library has its own tests, which need neither PostgreSQL nor a service. From
`libs/sanaa_common`:

    python -m pytest -q
    ruff check .
    black --check .
    python manage.py spectacular --validate --fail-on-warn

Frontend: `npm run lint` and `npm run build` in the `frontend` folder.

### Continuous integration (M2.4)
GitHub Actions runs the same checks on every pull request and on every push to `main`
(`.github/workflows`). Each part of the repository has its own workflow, and its checks run
only when that part changes:

| Workflow | Runs when this changes | Checks |
|---|---|---|
| `ci-jobs.yml` | `services/jobs/`, `libs/sanaa_common/`, the boundary check, `docker-compose.yml`, the CI files | ruff, black, import-linter, service boundaries, migrations, pytest (PostgreSQL 16), OpenAPI schema |
| `ci-notifications.yml` | the same, for `services/notifications/` | the same checks, for the notifications service |
| `ci-auth.yml` | the same, for `services/auth/` | the same checks, for the auth service |
| `ci-workers.yml` | the same, for `services/workers/` | the same checks, for the workers service |
| `ci-frontend.yml` | `frontend/`, the CI files | `npm ci`, `npm run lint`, `npm run build` |

The Python checks live in `python-service.yml`. Each service has a small workflow that calls it;
the notifications workflow was added in M4.2.

When nothing of a part changed, its `checks` job is skipped, and GitHub counts a skipped
job as passed. So `main` can require the checks of every part: `jobs / checks`, `auth / checks`,
`workers / checks`, `notifications / checks` and `checks` (frontend).

### Contracts between services (M3.5)
Every answer of an internal endpoint, and every event, has a JSON Schema in
`libs/sanaa_common/sanaa_common/contracts/` (`events/` for the five events of section 5). They
ship with the library: `from sanaa_common import contracts`.

| Contract | Endpoint or event | Provider test | Consumer test |
|---|---|---|---|
| `users` | `GET /internal/users` (auth) | `services/auth/apps/accounts/tests/test_contracts.py` | jobs `apps/jobs/tests/test_contracts.py`, workers `tests/test_contracts_consumer.py` |
| `trades_exists`, `can_apply`, `search_area`, `profiles`, `profile_user` | the internal endpoints of workers | `services/workers/tests/test_contracts.py` | jobs `apps/jobs/tests/test_contracts.py` |
| `events/<name>.json` | the five events published by jobs | the `published` fixture of `services/jobs/conftest.py` checks every event a test publishes | `services/notifications/apps/notifications/tests/test_services.py` (M4.2) |

- The **provider** test calls its real endpoint and validates the answer with
  `contracts.validate(name, data)`.
- The **consumer** test takes the examples written in the schema (`contracts.examples(name)`),
  plays them behind the real HTTP layer and checks the plain data its client function returns.
- The in-memory fakes of the tests (`tests/fake_auth.py`, `tests/fake_workers.py`) are checked
  against the same schemas, so the other tests never run on a wrong answer.

**To change a contract, change the schema first, in its own pull request.** A renamed, removed
or new field (the schemas refuse unknown fields) then fails the provider test and the
consumer test, and the provider and the consumers are updated in the next pull requests. Never
change an endpoint or a client without its schema.

## Architecture
The auth service (`services/auth`, app `accounts`) owns the users, the roles and the tokens.
The workers service (`services/workers`, app `workers`) owns the trades, the worker profiles,
the portfolio posts and their photos (M3.2).
The jobs service (`services/jobs`, apps `jobs` and `reviews`) owns the requests, the
applications, the reviews and the request photos (M3.3). The notifications service
(`services/notifications`, app `notifications`) owns the notifications and the ids of the
events it processed, reads the events from RabbitMQ (M4.2) and serves them at
`/api/v1/notifications` without requiring a role (M4.3). No service but auth has a users
table: each reads the user id and the roles from the token
(`JWTStatelessUserAuthentication`). Jobs asks auth for names and phones and workers for
trades, profiles and scores through `apps/jobs/clients.py` (HTTP, internal endpoints);
workers asks auth only for names; notifications calls no service at all. If a service is
down, the pages that need it answer 503; the rest works. A service finds another one by its
name in Consul (M5.4, `libs/sanaa_common/sanaa_common/discovery.py`): it asks for the
instances whose health check passes, keeps the answer ten seconds and uses the instances in
turn. No service address is written in the code or in a compose file, except Consul's own
(`scripts/check_boundaries.py` checks it).

- Layers inside a module: `urls` then `apis` (thin DRF views) then `services` (rules and writes) then `selectors` (reads) then `models`.
- Between modules: only through `services` and `selectors`, with plain ids (no foreign keys across modules, no imports of another module's models).
- Module order: `reviews` can use `jobs`. `jobs` and `reviews` reach the other services only through `jobs.clients`, and `workers` only through `workers.clients`. `sanaa_common` (in `libs/`) never imports an app.
- `import-linter` checks these rules in each service and must stay green.
- `scripts/check_boundaries.py` (M3.4) checks that no service imports another service's app, points a ForeignKey, a table or a migration at another service, lists a foreign app in `INSTALLED_APPS` or reads another service's database. CI runs it for each service.
- Errors are JSON `{"message": ...}` with 400, 403, 404 or 409.
- The score of a worker is the average rating weighted by the number of reviews. The score is updated by the workers consumer from the `review.created` event (M4.6); jobs no longer calls workers to change it (M4.7), so the score changes a moment after the review.

## Privacy rules (FC2)
- A phone number is shown only to the person it belongs to, to the client who owns a request (the phones of the applicants and of the confirmed worker), and to nobody else. The public worker pages never show a phone.
- The exact position of a request is shown only to the client who created it. Workers see the general area only. The base position of a worker is shown only to the worker.
- Uploaded photos lose their metadata (EXIF, GPS position, camera) when they are saved (`sanaa_common/images.py`), their file names are random, and they are never served from a public folder: the API gives a signed link (valid one hour) only to a user allowed to see the photo, and a small Django view serves the file for that link (`sanaa_common/photo_urls.py`). A forged or expired link gives 404.
- `services/jobs/tests/test_privacy.py` checks all of this on every endpoint of jobs, `services/auth/apps/accounts/tests/test_privacy.py` on the auth endpoints and `services/workers/tests/test_privacy.py` on the workers endpoints.

## Deployment
The single-server HTTPS deployment of the GP project (Caddy and `docker-compose.prod.yml`)
is kept in the tag `v1.0-monolith`: `git checkout v1.0-monolith` and follow its README.

The microservices run on the team's four PCs, five logical servers (`docs/servers.md`,
prepared in M6.1). Each server starts only its own part, with one command, from the
repository root (task M6.2):

| Server | PC | File | Env file (from its `.example`) | Command |
|---|---|---|---|---|
| S1 infrastructure | Djasser | `infra/compose/s1.yml` | `infra/env/s1.env` | `docker compose -f infra/compose/s1.yml --env-file infra/env/s1.env up -d` |
| S2 auth | Salah | `infra/compose/s2.yml` | `infra/env/s2.env` | `docker compose -f infra/compose/s2.yml --env-file infra/env/s2.env up -d` |
| S3 workers | Kamel | `infra/compose/s3.yml` | `infra/env/s3.env` | `docker compose -f infra/compose/s3.yml --env-file infra/env/s3.env up -d` |
| S4 jobs | Sami | `infra/compose/s4.yml` | `infra/env/s4.env` | `docker compose -f infra/compose/s4.yml --env-file infra/env/s4.env up -d` |
| S5 notifications | Djasser | `infra/compose/s5.yml` | `infra/env/s5.env` | `docker compose -f infra/compose/s5.yml --env-file infra/env/s5.env up -d` |

Before the first start, on each PC:
1. Load the images of the tag `v1.0-ms` (`python infra/servers/images.py load ...`, M6.1).
2. Copy `infra/env/sN.env.example` to `infra/env/sN.env` and fill it in: the PC's Tailscale
   address (`SERVICE_ADDRESS`), S1's address (`CONSUL_HOST`, `RABBITMQ_URL`), the secrets.
   `INTERNAL_SERVICE_TOKEN` and the RabbitMQ password are the same on every server; each
   service has its own `SECRET_KEY` and database password. On Fedora: `chmod 600`.
3. The token keys: `infra/keys/jwt_public.pem` on every PC except S1 alone (S5 shares the PC
   with S1, so Djasser's PC has it), and `infra/keys/jwt_private.pem` **only on S2**.

Every published port is bound to the PC's Tailscale address only, databases and consumers
publish none, and each container restarts by itself, has a health check and a memory limit.
The services register in Consul on S1 with their PC's address, so no service address is
written anywhere: Traefik and the services find each other there. The start order of the
brief (S1, then S5, then S2 to S4, then the proxy) is task M6.3. Stop a server with the same
command and `down` instead of `up -d`.

## Project structure
    services/auth/           the auth service (M3.1): apps/accounts, the users, roles and tokens
    services/workers/        the workers service (M3.2): apps/workers, trades, profiles, posts
    services/jobs/           the jobs service (M3.3): apps/jobs and apps/reviews, requests,
                             applications, reviews, and the end-to-end and privacy tests
    services/notifications/  the notifications service (M4.2, M4.3): apps/notifications, the
                             notifications, processed events, the RabbitMQ consumer and API
    libs/                    sanaa_common, the code shared by the services (M2.2)
    infra/                   traefik/, rabbitmq/, compose/ (one file per server), env/ (*.env.example),
                             keys/ (the token keys, never committed)
    scripts/                 make_jwt_keys.py (M3.1), check_boundaries.py (M3.4), seed_demo.py (M3.6),
                             smoke.py (M7.2)
    frontend/                React app (Vite)
    deploy/                  Caddyfile of the GP reverse proxy (removed when Traefik takes over)
    docs/                    project documents, servers.md, proof of the deployment

Each folder has a README that says who owns it.

## Git workflow
`main` is stable. Work on `feature/<task-id>-name` (for example `feature/M2.1-repository-layout`), open a pull request whose description repeats the task's "Done when" line, and get Djasser's review before merging. One task is one pull request.
