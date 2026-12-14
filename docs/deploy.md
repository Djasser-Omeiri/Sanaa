# Deployment on the servers (task M6.3)

How the whole system is started on the four PCs (five logical servers), in the order of the
brief's deployment guide, how it is checked, and how to go back. The servers, their PCs and
their firewall rules are in [`servers.md`](servers.md) (M6.1); the compose file and env file of
each server in [`infra/compose/`](../infra/compose/README.md) and `infra/env/` (M6.2).

No address is written here (the repository is public): `<S1 address>` is S1's Tailscale
address (`tailscale ip -4` on Djasser's PC, or `infra/env/servers.env`).

## Before the first start

On every PC, from the repository root:

1. `git switch main` and `git pull`.
2. The images of the tag `v1.0-ms` are loaded (`python infra/servers/images.py ids` prints the
   same ids on every PC, M6.1). S1 alone runs the React app: after a frontend change, Djasser
   rebuilds it with `docker build -t sanaa/frontend:v1.0-ms frontend`.
3. The server's env file exists and is filled (`infra/env/sN.env` from its `.example`, M6.2).
4. The token keys: `infra/keys/jwt_public.pem` on every PC, `infra/keys/jwt_private.pem` on S2
   only.
5. The local stack (root `docker-compose.yml`) is stopped: it uses the same ports.

| Server | PC | Command (replace `up -d` by `down` to stop it) |
|---|---|---|
| S1 infrastructure | Djasser | `docker compose -f infra/compose/s1.yml --env-file infra/env/s1.env up -d` |
| S5 notifications | Djasser | `docker compose -f infra/compose/s5.yml --env-file infra/env/s5.env up -d` |
| S2 auth | Salah | `docker compose -f infra/compose/s2.yml --env-file infra/env/s2.env up -d` |
| S3 workers | Kamel | `docker compose -f infra/compose/s3.yml --env-file infra/env/s3.env up -d` |
| S4 jobs | Sami | `docker compose -f infra/compose/s4.yml --env-file infra/env/s4.env up -d` |

## The order of the brief

### 1. Prepare the servers

Done in M6.1: Docker on every PC, the private network, the firewall rules, the same image tag
everywhere (`docs/servers.md`).

### 2. Start the broker and the registry (S1)

```
docker compose -f infra/compose/s1.yml --env-file infra/env/s1.env up -d rabbitmq consul
```

Check, before any service runs:

- RabbitMQ page `http://<S1 address>:15672`, user `sanaa`: in Admin, the user `sanaa` and the
  virtual host `sanaa`; in Exchanges, `sanaa.events` (topic) and `sanaa.dlx` (fanout); in
  Queues, `notifications.q`, `workers.q` and `dead.q`. They come from
  `infra/rabbitmq/definitions.json`, so an event published before a consumer runs is kept.
- Consul page `http://<S1 address>:8500` answers. Only the React app's entry (`frontend`) is
  listed, critical until step 4.

### 3. Deploy the microservices

S5 first, so the consumer of the notifications is ready, then the three others (any order):

```
docker compose -f infra/compose/s5.yml --env-file infra/env/s5.env up -d   # S5, Djasser's PC
docker compose -f infra/compose/s2.yml --env-file infra/env/s2.env up -d   # S2, Salah's PC
docker compose -f infra/compose/s3.yml --env-file infra/env/s3.env up -d   # S3, Kamel's PC
docker compose -f infra/compose/s4.yml --env-file infra/env/s4.env up -d   # S4, Sami's PC
```

Each HTTP service registers itself in Consul with its PC's address (M5.1); each container is
healthy after about 30 seconds (`docker compose -f infra/compose/sN.yml --env-file
infra/env/sN.env ps`). A service started before Consul answers stops and is started again by
Docker until it can register.

### 4. Configure the reverse proxy (S1)

```
docker compose -f infra/compose/s1.yml --env-file infra/env/s1.env up -d traefik frontend
```

Traefik reads its routes from Consul (M5.2): no route file to edit.

### 5. Test

- Consul page `http://<S1 address>:8500`: every service passing, each with its own server
  address.
- Traefik dashboard `http://<S1 address>:8081/dashboard/`: the routers exist.
- One request per service through S1 (below), then the full story and the asynchronous test
  from outside (M6.4).

One request per route, from any PC of the team (PowerShell):

```
foreach ($p in "/api/v1/trades","/api/v1/requests/mine","/api/v1/workers/1/reviews","/api/v1/notifications","/api/v1/me","/","/internal/users") { "{0,-28} {1}" -f $p, (curl.exe -s -o NUL -w "%{http_code}" "http://<S1 address>$p") }
```

On Fedora: `for p in ...; do curl -s -o /dev/null -w "%{http_code}\n" "http://<S1 address>$p"; done`.

## Results (14 Dec 2026)

Started in the order above; every check passed.

| Check | Expected | Result |
|---|---|---|
| RabbitMQ before any service: user and vhost `sanaa`, exchange `sanaa.events`, queues `notifications.q`, `workers.q`, `dead.q` | present | ok |
| Consul: `notifications` on S1's address, port 8004 | passing | ok |
| Consul: `auth` on S2's address, port 8001 | passing | ok |
| Consul: `workers` on S3's address, ports 8002 and 8012 (two instances) | passing | ok |
| Consul: `jobs` on S4's address, port 8003 | passing | ok |
| Consul: `frontend` (the React app on S1) | passing | ok |
| Traefik dashboard: routers `auth`, `auth-login`, `workers`, `jobs`, `jobs-reviews`, `notifications`, `frontend` | present | ok |
| `GET /api/v1/trades` through S1 (workers) | 401 (reached, asks for a login) | ok |
| `GET /api/v1/requests/mine` (jobs) | 401 | ok |
| `GET /api/v1/workers/1/reviews` (jobs, by the priority rule) | 401 | ok |
| `GET /api/v1/notifications` (notifications) | 401 | ok |
| `GET /api/v1/me` (auth) | 401 | ok |
| `GET /` (the React app) | 200 | ok |
| `GET /internal/users` (no router) | 404 | ok |

The screenshots of these pages are collected in `docs/proof/` (M6.5).

## Going back

- **Stop one server:** the same command with `down`
  (`docker compose -f infra/compose/sN.yml --env-file infra/env/sN.env down`). The data stays in
  its volumes; `down -v` would delete it, never use it on a server.
- **Stop everything:** in the reverse order: S1's `traefik frontend`, then S4, S3, S2, S5, then
  the rest of S1.
- **Previous images:** before loading new images, keep the current ones under another tag on
  each PC, for example `docker tag sanaa/jobs:v1.0-ms sanaa/jobs:v1.0-ms-prev` (one line per
  image). To go back, set `TAG=v1.0-ms-prev` in `infra/env/sN.env` and run the server's
  `up -d` again: Docker recreates only the containers whose image changed.
- **Previous code:** `git switch` to the previous commit or tag, then the same `up -d`; the
  compose and env files are read from the working copy.
- **One PC instead of four** (if the network fails on the demo day): stop the server on the PC,
  then start the local stack from the repository root with `docker compose up -d --build` and
  open `http://localhost` (README, "Run it on your machine").

**Owner:** Salah (task M6.3).
