# services/workers

The workers service (task M3.2): the trades, the worker profiles, the portfolio posts and
their photos, the staff moderation of posts, and the search of workers. Its data lives only
here, in its own database. It verifies the tokens of auth alone, with the public key; its
only call to another service is `GET /internal/users` on auth, once per page, for the names.

**Owner:** Kamel (tasks M3.2, M3.7, M4.6). M3.2 was done by Sami.

| | |
|---|---|
| Port | 8002 (`gunicorn`, `config.settings.prod`) |
| Database | `workers-db` (its own PostgreSQL). The trades come with the migrations (data migration `0002_default_trades`). |
| Photos | the `workers-media` volume, mounted on `/app/media` by every instance of workers. Never served as a folder: only through the signed links `/api/v1/photos/post/{token}` (GP task A3.2). |
| Public API (through Traefik) | `GET /api/v1/trades`; `/api/v1/workers` (search), `/api/v1/workers/me/profile`, `/api/v1/workers/me/posts` and `DELETE /api/v1/workers/me/posts/{id}`, `/api/v1/workers/{id}`, `/api/v1/workers/{id}/posts`; `/api/v1/staff/posts/...`; `/api/v1/photos/post/{token}` |
| Not here | `/api/v1/workers/{id}/reviews` stays with the reviews in jobs (M3.3) |
| For other services only (`X-Service-Token`) | `GET /internal/trades/exists`, `/internal/workers/{user_id}/can-apply`, `/internal/workers/{user_id}/search-area`, `/internal/workers/profiles`, `/internal/workers/profiles/{id}/user` (M1.2), and the temporary `POST /internal/workers/{user_id}/score-update` (deleted by M4.6) |
| Health | `GET /health` |

## Commands

The container runs `migrate` by itself at start, then gunicorn. It has no code mount (like
auth): a change in this folder needs `docker compose up --build -d workers`.

## Tests and checks

From this folder (the shared library installed with `pip install -e ../../libs/sanaa_common`),
or with `docker compose exec workers ...`:

```
python -m pytest -q
ruff check . && black --check . && lint-imports
python manage.py makemigrations --check --dry-run
```

The tests use the public test keys and a fake auth service (`tests/fake_auth.py`): they never
call the real auth. `tests/test_story.py`, `tests/test_photo_links.py`, `tests/test_privacy.py`
and `tests/test_tokens.py` check the card of M3.2.
