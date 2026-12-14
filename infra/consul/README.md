# infra/consul

- `frontend.json`: the Consul definition of the React app (task M5.2). The four services
  register themselves at start (M5.1, `sanaa_common.consul`), but the app image is nginx with
  no Python, so Consul reads this file at start instead (mounted in `/consul/config`). Its tags
  give Traefik the `frontend` router, `PathPrefix(/)` without `/api/` and `/internal`, at the
  lowest priority; its health check is `GET /health` of the app container.

A change of this file needs `docker compose restart consul`; the services register again by
themselves within 30 seconds.

**Owner:** Salah (tasks M5.1, M5.2).
