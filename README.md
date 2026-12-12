# SANAA (صنعة)

[![CI monolith](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-monolith.yml/badge.svg)](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-monolith.yml)
[![CI frontend](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-frontend.yml/badge.svg)](https://github.com/Djasser-Omeiri/Sanaa/actions/workflows/ci-frontend.yml)

A marketplace that connects clients with local manual workers (plumbers, electricians, painters...).
A client posts a request, workers nearby apply, the client picks one, the job is done and the client
leaves a review that updates the worker's score.

Stack: Django 6 + Django REST Framework + JWT (backend), PostgreSQL, React + Vite (frontend), Docker Compose.

The GP project (the modular monolith) is frozen in the tag `v1.0-monolith`. It is now being
split into four services (auth, workers, jobs, notifications) behind Traefik, with RabbitMQ
and Consul. Until the services exist, the monolith runs from `services/monolith`, exactly
as before.

## Roles
- **Client** posts requests (with photos and a position), sees the applicants, confirms one worker, marks the job completed, reviews the worker.
- **Worker** builds a profile and a portfolio, finds open requests nearby, applies.
- **Staff** approves or rejects the portfolio posts of workers.

## Run it on your machine
1. Install Docker Desktop and Git.
2. `git clone <repository url>` then `cd sanaa`
3. Copy `.env.example` to `.env` (`Copy-Item .env.example .env` on Windows, `cp` on Linux or macOS),
   then replace every `change-me` value (see "The local stack" below).
4. `docker compose up --build` (from the repository root). Wait until `docker compose ps` shows
   every container healthy.
5. In a second terminal: `docker compose exec backend python manage.py migrate`
6. Optional demo data: `docker compose exec backend python manage.py seed_demo`
7. API documentation: http://localhost:8080/api/docs/
8. Frontend: `cd frontend`, then `npm install`, then create `frontend/.env.local` with
   `VITE_API_URL=http://localhost/api/v1` (the API through Traefik) and `VITE_USE_MOCK_AUTH=false`,
   then `npm run dev` and open http://localhost:5173

### The local stack
`docker compose up` starts the whole infrastructure of the microservices on one machine
(task M2.3). Until the services exist, Traefik sends every `/api/v1` path to the monolith.

| Container | Image (pinned) | Address on your PC | What |
|---|---|---|---|
| `traefik` | `traefik:v3.8.2` | http://localhost (API: `/api/v1/...`) | the entry point; must stay on Traefik **v3** |
| | | http://localhost:8081/dashboard/ | Traefik dashboard: the routers and services |
| `consul` | `hashicorp/consul:2.1.1` | http://localhost:8500 | Consul page: the registered services (M5.1) |
| `rabbitmq` | `rabbitmq:4.4.1-management` | http://localhost:15672 | RabbitMQ page (log in with `RABBITMQ_USER` / `RABBITMQ_PASSWORD`); AMQP on 5672 |
| `backend` | built from `services/monolith` | http://localhost:8080 | the monolith (API docs: `/api/docs/`) |
| `db` | `postgres:16.16` | localhost:5432 | the monolith's database |
| `auth-db`, `workers-db`, `jobs-db`, `notifications-db` | `postgres:16.16` | not published | one database per future service |

RabbitMQ loads `infra/rabbitmq/definitions.json` at startup: the `sanaa` user and virtual
host (the default `guest` user does not exist), the topic exchange `sanaa.events`, the
fanout exchange `sanaa.dlx`, and the quorum queues `notifications.q`, `workers.q` and
`dead.q`. They exist before any service runs, so an event published early waits in its
queue.

The variables of `.env` (copy `.env.example`; never commit `.env`):

| Variable | Used by | Meaning |
|---|---|---|
| `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS` | backend | Django settings |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `DATABASE_URL` | db, backend | the monolith's database |
| `INTERNAL_SERVICE_TOKEN` | the services | secret for calls between services (M1.1) |
| `RABBITMQ_USER`, `RABBITMQ_PASSWORD` | rabbitmq | the RabbitMQ user (letters, digits, `-` and `_` only) |
| `RABBITMQ_URL` | jobs, notifications (later) | `amqp://<user>:<password>@rabbitmq:5672/sanaa` |
| `CONSUL_HOST` | the services (later) | where the services register and find each other |
| `AUTH_DB_PASSWORD`, `WORKERS_DB_PASSWORD`, `JOBS_DB_PASSWORD`, `NOTIFICATIONS_DB_PASSWORD` | the four service databases | each database's password (user and database are named after the service) |

If a variable is missing, `docker compose up` stops at once and names it.

### Demo accounts
`seed_demo` fills an empty database (running it twice changes nothing). The password of every account is `Demo-Pass-2026`.

| Role | Phone | Name |
|---|---|---|
| staff | 0555100000 | Demo Staff |
| client | 0555100001 | Amine Benali |
| client | 0555100002 | Lydia Hamidi |
| worker | 0555100011 | Karim Mansouri (plumber, score 4.5) |
| worker | 0555100012 | Yacine Boudiaf (electrician) |
| worker | 0555100013 | Samir Ouali (plumber, score 3.0) |

It also creates six requests in every state: open, with applicants, worker confirmed and completed with a review.

## Tests and checks
Run them from the `services/monolith` folder (or with `docker compose exec backend ...`). The tests need PostgreSQL.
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
| `ci-frontend.yml` | `frontend/`, the CI files | `npm ci`, `npm run lint`, `npm run build` |

The Python checks live in `python-service.yml`. When a service appears (auth, workers, jobs,
notifications), copy `ci-monolith.yml` to `ci-<service>.yml` and change `service: monolith`;
add its badge above.

When nothing of a part changed, its `checks` job is skipped, and GitHub counts a skipped
job as passed. So `main` can require the checks of every part: `monolith / checks` and
`checks` (frontend), plus one line per new service.

## Architecture
A modular monolith. Four apps in `services/monolith/apps`: `accounts`, `workers`, `jobs`, `reviews`.

- Layers inside a module: `urls` then `apis` (thin DRF views) then `services` (rules and writes) then `selectors` (reads) then `models`.
- Between modules: only through `services` and `selectors`, with plain ids (no foreign keys across modules, no imports of another module's models).
- Module order: `reviews` can use `jobs`, `jobs` can use `workers`, `workers` can use `accounts`. `sanaa_common` (in `libs/`) never imports an app.
- `import-linter` checks these rules (5 contracts) in the tests and must stay green.
- Errors are JSON `{"message": ...}` with 400, 403, 404 or 409.
- The score of a worker is the average rating weighted by the number of reviews; `workers.services.update_score` is called in the same transaction as the review.

## Privacy rules (FC2)
- A phone number is shown only to the person it belongs to, to the client who owns a request (the phones of the applicants and of the confirmed worker), and to nobody else. The public worker pages never show a phone.
- The exact position of a request is shown only to the client who created it. Workers see the general area only. The base position of a worker is shown only to the worker.
- Uploaded photos lose their metadata (EXIF, GPS position, camera) when they are saved (`sanaa_common/images.py`), their file names are random, and they are never served from a public folder: the API gives a signed link (valid one hour) only to a user allowed to see the photo, and a small Django view serves the file for that link (`sanaa_common/photo_urls.py`). A forged or expired link gives 404.
- `services/monolith/tests/test_privacy.py` checks all of this on every endpoint.

## Deployment
The single-server HTTPS deployment of the GP project (Caddy and `docker-compose.prod.yml`)
is kept in the tag `v1.0-monolith`: `git checkout v1.0-monolith` and follow its README.
The microservices are deployed on the team's PCs (`docs/servers.md`), with one compose file
per server in `infra/compose/` (task M6.2).

## Project structure
    services/monolith/       the Django monolith: config/ (settings),
                             apps/ (accounts, workers, jobs, reviews), tests/ (end-to-end and privacy tests)
    services/auth/, workers/, jobs/, notifications/
                             the future services (empty until their task)
    libs/                    sanaa_common, the code shared by the services (M2.2)
    infra/                   traefik/, rabbitmq/, compose/ (one file per server), env/ (*.env.example)
    scripts/                 seed_demo.py and smoke.py (M3.6, M7.2)
    frontend/                React app (Vite)
    deploy/                  Caddyfile of the GP reverse proxy (removed when Traefik takes over)
    docs/                    project documents, servers.md, proof of the deployment

Each folder has a README that says who owns it.

## Git workflow
`main` is stable. Work on `feature/<task-id>-name` (for example `feature/M2.1-repository-layout`), open a pull request whose description repeats the task's "Done when" line, and get Djasser's review before merging. One task is one pull request.
