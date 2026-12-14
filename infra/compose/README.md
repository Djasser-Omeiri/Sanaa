# infra/compose

One compose file per server (task M6.2), for the deployment on the team's PCs. The local
stack (everything on one machine, built from the code) stays in the root `docker-compose.yml`.

| File | Server | Containers | Published (on the PC's Tailscale address) |
|---|---|---|---|
| `s1.yml` | S1 infrastructure | rabbitmq, consul, traefik, frontend | 80, 8081, 8500, 5672, 15672 |
| `s2.yml` | S2 auth | auth, auth-db | 8001 |
| `s3.yml` | S3 workers | workers, workers-2, workers-consumer, workers-db | 8002, 8012 |
| `s4.yml` | S4 jobs | jobs, outbox, jobs-db | 8003 |
| `s5.yml` | S5 notifications | notifications, notifications-consumer, notifications-db | 8004 |

Each file is its own compose project (`sanaa-s1` to `sanaa-s5`), so S1 and S5 run side by
side on Djasser's PC. The images are the `sanaa/*:${TAG}` images shipped with
`infra/servers/images.py` (M6.1), not built here. A file never waits for a container of
another server: a service that starts before Consul (S1) is up stops, and Docker starts it
again until it can register (`restart: unless-stopped`).

The commands, the env files and the keys: see "Deployment" in the root README.

**Owner:** Salah (task M6.2).
