# SANAA (صنعة)

A marketplace that connects clients with local manual workers (plumbers, electricians, painters...).
A client posts a request, workers nearby apply, the client picks one, the job is done and the client
leaves a review that updates the worker's score.

Stack: Django 6 + Django REST Framework + JWT (backend), PostgreSQL, React + Vite (frontend), Docker Compose.

## Roles
- **Client** posts requests (with photos and a position), sees the applicants, confirms one worker, marks the job completed, reviews the worker.
- **Worker** builds a profile and a portfolio, finds open requests nearby, applies.
- **Staff** approves or rejects the portfolio posts of workers.

## Run it on your machine
1. Install Docker Desktop and Git.
2. `git clone <repository url>` then `cd sanaa`
3. Copy `.env.example` to `.env` (`Copy-Item .env.example .env` on Windows, `cp` on Linux or macOS).
4. `docker compose up --build`
5. In a second terminal: `docker compose exec backend python manage.py migrate`
6. Optional demo data: `docker compose exec backend python manage.py seed_demo`
7. API documentation: http://localhost:8080/api/docs/
8. Frontend: `cd frontend`, then `npm install`, then create `frontend/.env.local` with
   `VITE_API_URL=http://localhost:8080/api/v1` and `VITE_USE_MOCK_AUTH=false`, then `npm run dev`
   and open http://localhost:5173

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
Run them from the `backend` folder (or with `docker compose exec backend ...`). The tests need PostgreSQL.

    python -m pytest -q          # unit tests, end-to-end tests of the main flow, privacy tests
    ruff check .
    black --check .
    lint-imports                 # the layer and module rules
    python manage.py makemigrations --check --dry-run
    python manage.py spectacular --validate --fail-on-warn

Frontend: `npm run lint` and `npm run build` in the `frontend` folder.

## Architecture
A modular monolith. Four apps in `backend/apps`: `accounts`, `workers`, `jobs`, `reviews`.

- Layers inside a module: `urls` then `apis` (thin DRF views) then `services` (rules and writes) then `selectors` (reads) then `models`.
- Between modules: only through `services` and `selectors`, with plain ids (no foreign keys across modules, no imports of another module's models).
- Module order: `reviews` can use `jobs`, `jobs` can use `workers`, `workers` can use `accounts`. `common` never imports an app.
- `import-linter` checks these rules (5 contracts) in the tests and must stay green.
- Errors are JSON `{"message": ...}` with 400, 403, 404 or 409.
- The score of a worker is the average rating weighted by the number of reviews; `workers.services.update_score` is called in the same transaction as the review.

## Privacy rules (FC2)
- A phone number is shown only to the person it belongs to, to the client who owns a request (the phones of the applicants and of the confirmed worker), and to nobody else. The public worker pages never show a phone.
- The exact position of a request is shown only to the client who created it. Workers see the general area only. The base position of a worker is shown only to the worker.
- Uploaded photos lose their metadata (EXIF, GPS position, camera) when they are saved (`common/images.py`), their file names are random, and they are never served from a public folder: the API gives a signed link (valid one hour) only to a user allowed to see the photo, and a small Django view serves the file for that link (`common/photo_urls.py`). A forged or expired link gives 404.
- `backend/tests/test_privacy.py` checks all of this on every endpoint.

## Deployment with HTTPS
Only the reverse proxy (Caddy) is open to the internet. It gets and renews the HTTPS certificate by itself, sends `/api` to the backend (photos included) and serves the built React app. The database and the backend have no published port.

1. Point a domain name to the server and open ports 80 and 443.
2. Build the frontend: `cd frontend && npm ci && npm run build` (creates `frontend/dist`).
3. In `.env` set a long random `SECRET_KEY`, `DEBUG=False`, a strong `POSTGRES_PASSWORD`, and the `DOMAIN`, `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` lines shown in `.env.example`. For the frontend build, `VITE_API_URL` is `https://<domain>/api/v1`.
4. `docker compose -f docker-compose.prod.yml --env-file .env up -d --build`
5. `docker compose -f docker-compose.prod.yml exec backend python manage.py migrate`

The production file runs `gunicorn` with `config.settings.prod` and `HTTPS_ONLY=true`: plain HTTP is redirected to HTTPS, cookies are secure and HSTS is sent. Note that `manage.py` and `wsgi.py` use `config.settings.dev` (which forces `DEBUG=True`) when nothing else is set, so never start the production backend without `DJANGO_SETTINGS_MODULE=config.settings.prod`.

### Try the production setup on your own computer
No server and no domain are needed. In `.env` use `DOMAIN=localhost`, `ALLOWED_HOSTS=localhost`, `CORS_ALLOWED_ORIGINS=https://localhost`, `CSRF_TRUSTED_ORIGINS=https://localhost` and `DEBUG=False`, build the frontend with `VITE_API_URL=https://localhost/api/v1`, then run steps 4 and 5 and open https://localhost. Caddy makes its own local certificate, so the browser shows a warning the first time: continue anyway. Ports 80 and 443 must be free.

## Project structure
    backend/    Django project: config/ (settings), common/ (shared helpers), apps/ (accounts, workers, jobs, reviews), tests/ (end-to-end and privacy tests)
    frontend/   React app (Vite)
    deploy/     Caddyfile of the reverse proxy
    docs/       project documents

## Git workflow
`main` is stable. Work on `feature/<task-id>-name`, open a pull request, get one review before merging (squash merge). One task is one pull request.
