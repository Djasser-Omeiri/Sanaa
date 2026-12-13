# infra/traefik

The Traefik reverse proxy (`traefik:v3.8.2`, version 3 is required).

- `traefik.yml`: the static configuration: entry point `web` on port 80, the dashboard and
  the `/ping` health check on 8081, the file provider.
- `routes.yml`: the static path routes (M2.3, M3.1, M3.2, M3.3): the auth, workers and jobs
  paths go to `auth:8001`, `workers:8002` and `jobs:8003`; any other path, such as `/internal`
  or an unknown `/api/v1` path, gets a 404 (there is no catch-all since M3.3). Task M5.2
  replaces it with the Consul catalog.

**Owner:** Salah (tasks M2.3, M5.2).
