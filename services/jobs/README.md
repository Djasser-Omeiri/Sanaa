# services/jobs

The jobs service (task M3.3): the job requests and their photos, the applications, and the
reviews of workers. Its data lives only here, in its own database. It verifies the tokens of
auth alone, with the public key; it asks auth for names and phones and workers for trades,
profiles and the search area. It never changes data of another service: a new review only
publishes `review.created`, and workers updates the score from that event (M4.6, M4.7).

**Owner:** Kamel (task M3.3); the outbox: Sami (task M4.1).

| | |
|---|---|
| Port | 8003 (`gunicorn`, `config.settings.prod`) |
| Database | `jobs-db` (its own PostgreSQL) |
| Photos | the `jobs-media` volume, mounted on `/app/media` by every instance of jobs. Never served as a folder: only through the signed link `GET /api/v1/photos/request/{token}` (GP task A3.2). |
| Public API (through Traefik) | `POST /api/v1/requests`, `GET /api/v1/requests/mine`, `/api/v1/requests/nearby`, `/api/v1/requests/{id}`; `POST /api/v1/requests/{id}/apply`, `GET /api/v1/requests/{id}/applications`; `POST /api/v1/requests/{id}/confirm/{application_id}`, `/api/v1/requests/{id}/complete`, `/api/v1/requests/{id}/review`; `GET /api/v1/applications/mine`; `/api/v1/staff/requests/...`; `GET /api/v1/workers/{id}/reviews`; `GET /api/v1/photos/request/{token}` |
| For other services only (`X-Service-Token`) | none since M3.2 (M4.6 replaces the score update with the `review.created` event) |
| Health | `GET /health` |

## Calls to the other services

`apps/jobs/clients.py` is the only door: auth for names and phones, workers for trades,
can-apply, the search area, profiles and the profile owner. All of these are reads: since
M4.7 jobs makes no write call to another service (the score update is an event).
A call has a timeout of 1 second to connect and 3 seconds to read, a write is never retried,
and a service that does not answer makes the page answer 503 with a message (M1.3, M3.3).

No address is written anywhere (M5.4): `sanaa_common.discovery` asks Consul for the passing
instances of `auth` or `workers` (kept 10 seconds) and uses them in turn, so two instances of
workers share the calls. An instance that cannot be connected to is skipped at once; no
passing instance gives 503 with the same message.

## Events: the outbox (M4.1)

jobs announces five events (`apps/jobs/events.py`, section 5 of the plan): `application.created`,
`application.confirmed`, `application.not_selected`, `request.completed` and `review.created`.

1. The service function calls `events.publish(name, data)` **inside its `transaction.atomic`**.
   `publish` checks `data` against the event's contract (M3.5) and writes one row in the
   `OutboxEvent` table (`jobs_outboxevent`). The row is saved with the change or rolled back
   with it, so a refused action announces nothing.
2. The `outbox` container (same image, `python manage.py publish_outbox`, `apps/jobs/outbox.py`)
   reads the unsent rows every second, in id order, 50 at a time. It publishes each one to the
   topic exchange `sanaa.events` with the event name as routing key, as a persistent message,
   waits for RabbitMQ's confirmation, then sets `sent_at`.
3. If RabbitMQ (or the database) fails, it logs the error, waits 2 seconds, reconnects and
   tries again; the rows stay unsent. `docker compose stop outbox` (SIGTERM) stops it after the
   event in progress.

The message (the envelope of section 5):

```json
{"event_id": "<uuid>", "name": "application.created", "version": 1,
 "occurred_at": "2026-12-13T21:40:00.123456+00:00",
 "data": {"request_id": 4, "client_user_id": 2, "worker_user_id": 5}}
```

A crash between the publish and `sent_at` sends the same event twice: delivery is "at least
once", and the consumers (M4.2, M4.6) ignore an `event_id` they already have. The messages are
published with `mandatory`: if no queue is bound to an event, RabbitMQ refuses it and the row
waits, instead of the event being lost.

```
docker compose logs -f outbox                                  # "sent event ..." lines
docker compose exec jobs python manage.py publish_outbox --once # send what waits, then exit
docker compose exec jobs python manage.py purge_outbox          # delete rows sent > 7 days ago
docker compose exec jobs-db psql -U jobs -d jobs -c "select id, name, sent_at from jobs_outboxevent order by id"
```

## Commands

The container runs `migrate` by itself at start, then gunicorn. It has no code mount (like auth
and workers): a change in this folder needs `docker compose up --build -d jobs`. To make the
staff account that moderates requests, use `create_staff` in the auth container (see
`services/auth/README.md`).

## Tests and checks

From this folder (the shared library installed with `pip install -e ../../libs/sanaa_common`),
or with `docker compose exec jobs ...`:

```
python -m pytest -q
ruff check . && black --check . && lint-imports
python manage.py makemigrations --check --dry-run
python manage.py spectacular --validate --fail-on-warn
```

The tests use the public test keys and two fakes: `tests/fake_auth.py` plays the auth service
and `tests/fake_workers.py` the workers service, with the same JSON as their real internal
endpoints. `apps/jobs/tests/test_clients_http.py` mocks the HTTP layer with `responses`: a
service that is down or too slow gives 503, a 404 on the search area means no area, a write is
sent exactly once, and the applicants list makes one `get_users` and one `get_profiles` call.
