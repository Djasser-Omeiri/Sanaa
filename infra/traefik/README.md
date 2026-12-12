# infra/traefik

The Traefik reverse proxy (`traefik:v3.8.2`, version 3 is required).

- `traefik.yml`: the static configuration: entry point `web` on port 80, the dashboard and
  the `/ping` health check on 8081, the file provider.
- `routes.yml`: the static path routes (M2.3): every `/api/v1` path goes to the monolith
  (`backend:8080`); any other path, such as `/internal`, gets a 404. Task M5.2 replaces it
  with the Consul catalog.

**Owner:** Salah (tasks M2.3, M5.2).
