# services/monolith

The GP modular monolith (tag `v1.0-monolith`), moved here from `backend/` in task M2.1.
It still runs exactly as before: the compose service is still called `backend`, so
`docker compose exec backend ...` keeps working.

**Owner:** none until M3.3. The service tasks cut it into `services/auth` (M3.1),
`services/workers` (M3.2) and `services/jobs` (M3.3, which renames this folder). Until then,
the future owner of the code you change is a required reviewer: Sami for `jobs` and
`reviews`, Kamel for `workers`, Djasser for `accounts`.

Run the tests and checks with `docker compose exec backend ...` (see the root README).
