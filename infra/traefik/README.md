# infra/traefik

The Traefik reverse proxy (`traefik:v3.8.2`, version 3 is required by `PathRegexp`).

- `traefik.yml`: the static configuration: entry point `web` on port 80 (the only address of
  the system), the dashboard and the `/ping` health check on 8081, and the `consulCatalog`
  provider (M5.2).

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
| `notifications` | notifications | `/api/v1/notifications...` | default |
| `frontend` | the React app | `/` except `/api/...` and `/internal...` | 1, the lowest |

Traefik's default priority is the length of the rule, so the reviews router needs a priority
above the length of the workers rule. A path that matches no router (an unknown `/api/...`
path, `/internal/...`) gets a 404.

See the routers: http://localhost:8081/dashboard/ (never published on the servers).

**Owner:** Salah (tasks M2.3, M5.2).
