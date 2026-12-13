# services/auth

The auth service (task M3.1): registration, login, refresh, `me`, the roles, and the **RS256**
tokens. It is the only service with a users table, and the only one that holds the private
key. Every other service verifies tokens alone with the public key.

**Owner:** Djasser.

| | |
|---|---|
| Port | 8001 (`gunicorn`, `config.settings.prod`) |
| Database | `auth-db` (its own PostgreSQL) |
| Public API (through Traefik) | `POST /api/v1/auth/register`, `/auth/login`, `/auth/refresh`, `GET/PATCH /api/v1/me` |
| For other services only | `GET /internal/users?ids=1,2` (needs `X-Service-Token`) |
| Health | `GET /health` |
| Admin page | none (the card lists only accounts, `/health` and the internal endpoint) |

## Keys

Tokens are signed with `JWT_PRIVATE_KEY_FILE` and checked with `JWT_PUBLIC_KEY_FILE`. The files
are never committed: make them with `python scripts/make_jwt_keys.py` (see "The RS256 keys"
in the root README). In compose they arrive as secrets in `/run/secrets/`. Tests always use
the public test keys of `sanaa_common.testing`, so they need no file.

## Commands

The container runs `migrate` by itself at start, then gunicorn.

```
docker compose exec auth python manage.py create_staff --phone 0555100000 --password "..." --full-name "Demo Staff"
```

`create_staff` is the only way to make a staff account (registration never gives the staff
role). Running it again for the same phone or email changes nothing.

Any other change to users (block an account, remove a role, reset a password) is done by the
team from the terminal, for example:

```
docker compose exec auth python manage.py changepassword 0555100000
docker compose exec auth python manage.py shell
>>> from apps.accounts.models import User, Role
>>> u = User.objects.get(phone="0555100000")
>>> u.is_active = False; u.save()                       # block (keeps the history)
>>> u.roles.remove(Role.objects.get(name="staff"))      # take away a role
```

Prefer blocking to deleting: the other services keep the user's id in their requests,
applications and reviews. A blocked user cannot log in; a token already issued still works
until it expires (at most 30 minutes), because the other services check tokens alone.

## Checks

From `services/auth` (tests need PostgreSQL), or with `docker compose exec auth ...`:

```
python -m pytest -q
ruff check .
black --check .
lint-imports
python manage.py makemigrations --check --dry-run
```
