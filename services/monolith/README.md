# services/monolith

The GP modular monolith (tag `v1.0-monolith`), moved here from `backend/` in task M2.1.
It still runs exactly as before: the compose service is still called `backend`, so
`docker compose exec backend ...` keeps working.

**Owner:** none until M3.3. The service tasks cut it into `services/auth` (M3.1, done:
`accounts` lives there now), `services/workers` (M3.2, done: `workers` lives there now) and
`services/jobs` (M3.3, which renames this folder). Until then, the future owner of the code
you change is a required reviewer: Sami for `jobs` and `reviews`.

Since M3.1 it has no users table. It trusts the token signed by auth (checked with the public
key, `JWT_PUBLIC_KEY_FILE`) and asks auth for names and phones (`AUTH_URL`). In the tests,
`tests/fake_auth.py` plays the auth service (users in memory, real tokens signed with the
test key), and `tests/demo_data.py` builds the old demo data for the privacy tests.

Since M3.2 it has no workers tables either. `apps/jobs/clients.py` calls the workers service
over HTTP (`WORKERS_URL`): trades, can-apply, search area, profiles, profile owner, and the
temporary score update after a review (`POST /internal/workers/{user_id}/score-update`,
replaced by the `review.created` event in M4.6). In the tests, `tests/fake_workers.py` plays
the workers service (trades, profiles and posts in memory, the same JSON as the real
endpoints); the `fake_services` fixture of `conftest.py` plugs both fakes in.

Run the tests and checks with `docker compose exec backend ...` (see the root README).
