# infra/traefik

The Traefik reverse proxy (`traefik:v3.8.2`, version 3 is required by `PathRegexp`).

- `traefik.yml`: the static configuration: entry point `web` on port 80 (the only address of
  the system), the dashboard and the `/ping` health check on 8081, the `consulCatalog`
  provider (M5.2), and the file provider for `dynamic.yml` (M5.5).
- `dynamic.yml`: the proxy rules of M5.5, as middlewares; no route.

There is no file of routes. Each service registers its routers in Consul as tags (M5.1:
`ROUTER_RULE`, `EXTRA_TAGS` in `docker-compose.yml`; the React app in
`infra/consul/frontend.json`), and Traefik builds its routers from them. Only the services with
`traefik.enable=true` are exposed, and only the instances whose health check passes get
traffic, so a new instance is used, and a dead one dropped, with no change here.

| Router | Service | Rule | Priority |
|---|---|---|---|
| `auth` | auth | `/api/v1/auth/...`, `/api/v1/me` | default (rule length) |
| `workers` | workers | `/api/v1/trades`, `/api/v1/workers...`, `/api/v1/staff/posts...`, `/api/v1/photos/post/...` | default (about 190) |
| `jobs` | jobs | `/api/v1/requests...`, `/api/v1/applications/mine`, `/api/v1/staff/requests...`, `/api/v1/photos/request/...` | default |
| `jobs-reviews` | jobs | `PathRegexp(^/api/v1/workers/[0-9]+/reviews/?$)` | 300, above workers |
| `auth-login` | auth | `Path(/api/v1/auth/login)`, with `login-ratelimit` | 400, above auth |
| `notifications` | notifications | `/api/v1/notifications...` | default |
| `frontend` | the React app | `/` except `/api/...` and `/internal...` | 1, the lowest |

Traefik's default priority is the length of the rule, so the reviews router needs a priority
above the length of the workers rule. A path that matches no router (an unknown `/api/...`
path, `/internal/...`) gets a 404.

## Proxy rules (M5.5)

The middlewares of `dynamic.yml` (used as `<name>@file`):

| Middleware | Where | What it does |
|---|---|---|
| `cors` | every router of port 80 (`entryPoints.web.http.middlewares`) | answers the preflight; allows only the origins of `ALLOWED_ORIGINS` (methods `GET POST PUT PATCH DELETE OPTIONS`, headers `Authorization Content-Type Accept X-Request-Id`) |
| `security-headers` | every router of port 80 | `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin` |
| `login-ratelimit` | the `auth-login` router (tag of auth) | 5 per minute on average, burst 5: the sixth login in a minute gets 429 |

`ALLOWED_ORIGINS` (compose, default `http://localhost:5173`) is read when Traefik starts: after
a change, `docker compose up -d traefik`. The app served by Traefik is on the same origin as the
API and needs no CORS; the services have no CORS code (django-cors-headers was removed).

The rate limit counts the address Traefik sees. On Docker Desktop, every client outside the PC
may show the same gateway address, so the five logins a minute can be shared by everyone.

`/internal/...` matches no router, so it answers 404 from outside.

Check every rule: `python scripts/check_proxy.py` from the repository root.

See the routers: http://localhost:8081/dashboard/ (never published on the servers).

**Owner:** Salah (tasks M2.3, M5.2); the proxy rules: Djasser (task M5.5).
