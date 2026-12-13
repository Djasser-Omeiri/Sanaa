# services/jobs

The jobs service (task M3.3): the job requests and their photos, the applications, and the
reviews of workers. Its data lives only here, in its own database. It verifies the tokens of
auth alone, with the public key; it asks auth for names and phones and workers for trades,
profiles, the search area and the temporary score update.

**Owner:** Kamel (task M3.3).

| | |
|---|---|
| Port | 8003 (`gunicorn`, `config.settings.prod`) |
| Database | `jobs-db` (its own PostgreSQL) |
| Photos | the `jobs-media` volume, mounted on `/app/media` by every instance of jobs. Never served as a folder: only through the signed link `GET /api/v1/photos/request/{token}` (GP task A3.2). |
| Public API (through Traefik) | `POST /api/v1/requests`, `GET /api/v1/requests/mine`, `/api/v1/requests/nearby`, `/api/v1/requests/{id}`; `POST /api/v1/requests/{id}/apply`, `GET /api/v1/requests/{id}/applications`; `POST /api/v1/requests/{id}/confirm/{application_id}`, `/api/v1/requests/{id}/complete`, `/api/v1/requests/{id}/review`; `GET /api/v1/applications/mine`; `/api/v1/staff/requests/...`; `GET /api/v1/workers/{id}/reviews`; `GET /api/v1/photos/request/{token}` |
| For other services only (`X-Service-Token`) | none since M3.2 (M4.6 replaces the score update with the `review.created` event) |
| Health | `GET /health` |

## Calls to the other services

`apps/jobs/clients.py` is the only door: `AUTH_URL` for names and phones, `WORKERS_URL` for
trades, can-apply, the search area, profiles, the profile owner and the temporary score update.
A call has a timeout of 1 second to connect and 3 seconds to read, a write is never retried,
and a service that does not answer makes the page answer 503 with a message (M1.3, M3.3).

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
