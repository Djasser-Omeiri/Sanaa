# SANAA (صنعة)

[![CI monolith](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-monolith.yml/badge.svg)](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-monolith.yml)
[![CI auth](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-auth.yml/badge.svg)](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-auth.yml)
[![CI workers](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-workers.yml/badge.svg)](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-workers.yml)
[![CI frontend](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-frontend.yml/badge.svg)](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-frontend.yml)

A marketplace that connects clients with local manual workers (plumbers, electricians, painters...).
A client posts a request, workers nearby apply, the client picks one, the job is done and the client
leaves a review that updates the worker's score.

Stack: Django 6 + Django REST Framework + JWT (backend), PostgreSQL, React + Vite (frontend), Docker Compose.

The GP project (the modular monolith) is frozen in the tag `v1.0-monolith`. It is now being
split into four services (auth, workers, jobs, notifications) behind Traefik, with RabbitMQ
and Consul. The auth service runs from `services/auth` (M3.1) and the workers service from
`services/workers` (M3.2); the rest of the monolith (jobs, reviews) runs from
`services/monolith` until its own task.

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
   every container healthy. The auth service migrates its own database at start.
6. In a second terminal: `docker compose exec backend python manage.py migrate`
7. Accounts: register in the app (client or worker). For a staff account:
   `docker compose exec auth python manage.py create_staff --phone 0555100000 --password "<a strong password>" --full-name "Demo Staff"`
   (see "Demo accounts" below).
8. API documentation: http://localhost:8001/api/docs/ (auth) and http://localhost:8080/api/docs/ (the rest)
9. Frontend: `cd frontend`, then `npm install`, then create `frontend/.env.local` with
   `VITE_API_URL=http://localhost/api/v1` (the API through Traefik) and `VITE_USE_MOCK_AUTH=false`,
   then `npm run dev` and open http://localhost:5173

### The local stack
`docker compose up` starts the whole infrastructure of the microservices on one machine
(task M2.3). Traefik sends `/api/v1/auth/*` and `/api/v1/me` to the auth service;
`/api/v1/trades`, `/api/v1/workers/...` (except `/api/v1/workers/{id}/reviews`),
`/api/v1/staff/posts/...` and `/api/v1/photos/post/...` to the workers service; and every
other `/api/v1` path to the monolith (`infra/traefik/routes.yml`).

| Container | Image (pinned) | Address on your PC | What |
|---|---|---|---|
| `traefik` | `traefik:v3.8.2` | http://localhost (API: `/api/v1/...`) | the entry point; must stay on Traefik **v3** |
| | | http://localhost:8081/dashboard/ | Traefik dashboard: the routers and services |
| `consul` | `hashicorp/consul:2.1.1` | http://localhost:8500 | Consul page: the registered services (M5.1) |
| `rabbitmq` | `rabbitmq:4.4.1-management` | http://localhost:15672 | RabbitMQ page (log in with `RABBITMQ_USER` / `RABBITMQ_PASSWORD`); AMQP on 5672 |
| `auth` | built from `services/auth` | http://localhost:8001 | the auth service (API docs: `/api/docs/`) |
| `workers` | built from `services/workers` | http://localhost:8002 | the workers service (API docs: `/api/docs/`); portfolio photos in the `workers-media` volume |
| `backend` | built from `services/monolith` | http://localhost:8080 | the monolith (API docs: `/api/docs/`) |
| `db` | `postgres:16.16` | localhost:5432 | the monolith's database |
| `auth-db` | `postgres:16.16` | not published | the auth service's database (the only users table) |
| `workers-db` | `postgres:16.16` | not published | the workers service's database (trades, profiles, posts) |
| `jobs-db`, `notifications-db` | `postgres:16.16` | not published | one database per future service |

RabbitMQ loads `infra/rabbitmq/definitions.json` at startup: the `sanaa` user and virtual
host (the default `guest` user does not exist), the topic exchange `sanaa.events`, the
fanout exchange `sanaa.dlx`, and the quorum queues `notifications.q`, `workers.q` and
`dead.q`. They exist before any service runs, so an event published early waits in its
queue.

The variables of `.env` (copy `.env.example`; never commit `.env`):

| Variable | Used by | Meaning |
|---|---|---|
| `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS` | backend, auth | Django settings (compose adds `auth` to the hosts of the auth container) |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `DATABASE_URL` | db, backend | the monolith's database |
| `INTERNAL_SERVICE_TOKEN` | the services | secret for calls between services (M1.1) |
| `RABBITMQ_USER`, `RABBITMQ_PASSWORD` | rabbitmq | the RabbitMQ user (letters, digits, `-` and `_` only) |
| `RABBITMQ_URL` | jobs, notifications (later) | `amqp://<user>:<password>@rabbitmq:5672/sanaa` |
| `CONSUL_HOST` | the services (later) | where the services register and find each other |
| `AUTH_URL` | backend, workers | where they find auth outside Docker (compose sets `http://auth:8001`) |
| `WORKERS_URL` | backend | where the monolith finds workers outside Docker (compose sets `http://workers:8002`) |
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
The `seed_demo` command of the GP project is gone (M3.1): it wrote into several services'
tables at once. `scripts/seed_demo.py` replaces it in M3.6, through the API. Until then,
register clients and workers in the app, and make staff accounts with `create_staff` (step 7
above). There is no admin page: other changes to users are made from the terminal (see
`services/auth/README.md`).

**After pulling M3.1**, the old users of the monolith's database are not moved to auth: start
from empty databases with `docker compose down -v`, then follow the steps above again.
**After pulling M3.2**, the same: the profiles and posts are not moved to workers-db, so run
`docker compose down -v` and `docker compose up --build -d` again.

## Tests and checks
Run them from the `services/monolith` folder (or with `docker compose exec backend ...`), and
the same list from `services/auth` and `services/workers` (or with `docker compose exec auth ...`,
`docker compose exec workers ...`). The tests need PostgreSQL.
Outside Docker, install the shared library once in your virtual environment, from the
repository root: `pip install -e libs/sanaa_common` (Docker does it by itself).

    python -m pytest -q          # unit tests, end-to-end tests of the main flow, privacy tests
    ruff check .
    black --check .
    lint-imports                 # the layer and module rules
    python manage.py makemigrations --check --dry-run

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
| `ci-monolith.yml` | `services/monolith/`, `libs/sanaa_common/`, the CI files | ruff, black, import-linter, migrations, pytest (PostgreSQL 16), OpenAPI schema |
| `ci-auth.yml` | `services/auth/`, `libs/sanaa_common/`, the CI files | the same checks, for the auth service |
| `ci-frontend.yml` | `frontend/`, the CI files | `npm ci`, `npm run lint`, `npm run build` |

The Python checks live in `python-service.yml`. When a service appears (workers, jobs,
notifications), copy `ci-monolith.yml` to `ci-<service>.yml` and change `service: monolith`;
add its badge above.

When nothing of a part changed, its `checks` job is skipped, and GitHub counts a skipped
job as passed. So `main` can require the checks of every part: `monolith / checks`, `auth / checks`,
`workers / checks` and
`checks` (frontend), plus one line per new service.

## Architecture
The auth service (`services/auth`, app `accounts`) owns the users, the roles and the tokens.
The workers service (`services/workers`, app `workers`) owns the trades, the worker profiles,
the portfolio posts and their photos (M3.2).
The rest is a modular monolith with two apps in `services/monolith/apps`: `jobs` and
`reviews`. No service but auth has a users table: each reads the user id and the roles from
the token (`JWTStatelessUserAuthentication`). The monolith asks auth for names and phones and
workers for trades, profiles and scores through `apps/jobs/clients.py` (HTTP, internal
endpoints); workers asks auth only for names. If a service is down, the pages that need it
answer 503; the rest works.

- Layers inside a module: `urls` then `apis` (thin DRF views) then `services` (rules and writes) then `selectors` (reads) then `models`.
- Between modules: only through `services` and `selectors`, with plain ids (no foreign keys across modules, no imports of another module's models).
- Module order: `reviews` can use `jobs`. `jobs` and `reviews` reach the other services only through `jobs.clients`, and `workers` only through `workers.clients`. `sanaa_common` (in `libs/`) never imports an app.
- `import-linter` checks these rules in each service and must stay green.
- Errors are JSON `{"message": ...}` with 400, 403, 404 or 409.
- The score of a worker is the average rating weighted by the number of reviews. Until M4.6 the review code calls the temporary internal endpoint `POST /internal/workers/{user_id}/score-update` of workers (M3.2); then the `review.created` event replaces it.

## Privacy rules (FC2)
- A phone number is shown only to the person it belongs to, to the client who owns a request (the phones of the applicants and of the confirmed worker), and to nobody else. The public worker pages never show a phone.
- The exact position of a request is shown only to the client who created it. Workers see the general area only. The base position of a worker is shown only to the worker.
- Uploaded photos lose their metadata (EXIF, GPS position, camera) when they are saved (`sanaa_common/images.py`), their file names are random, and they are never served from a public folder: the API gives a signed link (valid one hour) only to a user allowed to see the photo, and a small Django view serves the file for that link (`sanaa_common/photo_urls.py`). A forged or expired link gives 404.
- `services/monolith/tests/test_privacy.py` checks all of this on every endpoint of the monolith, `services/auth/apps/accounts/tests/test_privacy.py` on the auth endpoints and `services/workers/tests/test_privacy.py` on the workers endpoints.

## Deployment
The single-server HTTPS deployment of the GP project (Caddy and `docker-compose.prod.yml`)
is kept in the tag `v1.0-monolith`: `git checkout v1.0-monolith` and follow its README.
The microservices are deployed on the team's PCs (`docs/servers.md`), with one compose file
per server in `infra/compose/` (task M6.2).

## Project structure
    services/auth/           the auth service (M3.1): apps/accounts, the users, roles and tokens
    services/workers/        the workers service (M3.2): apps/workers, trades, profiles, posts
    services/monolith/       the rest of the Django monolith: config/ (settings),
                             apps/ (jobs, reviews), tests/ (end-to-end and privacy tests)
    services/jobs/, notifications/
                             the future services (empty until their task)
    libs/                    sanaa_common, the code shared by the services (M2.2)
    infra/                   traefik/, rabbitmq/, compose/ (one file per server), env/ (*.env.example),
                             keys/ (the token keys, never committed)
    scripts/                 make_jwt_keys.py (M3.1), seed_demo.py and smoke.py (M3.6, M7.2)
    frontend/                React app (Vite)
    deploy/                  Caddyfile of the GP reverse proxy (removed when Traefik takes over)
    docs/                    project documents, servers.md, proof of the deployment

Each folder has a README that says who owns it.

## Git workflow
`main` is stable. Work on `feature/<task-id>-name` (for example `feature/M2.1-repository-layout`), open a pull request whose description repeats the task's "Done when" line, and get Djasser's review before merging. One task is one pull request.
