# Servers

The four PCs of the team are the servers of the microservices project: five logical servers
on four PCs (section 9 of the architecture document). This file is written in task M0.1
(machines and access) and completed in task M6.1 (prepare the servers).

No password, key or token goes in this file.

## Network

The PCs are joined in one **Tailscale** network (a free VPN), because the members are not
always in the same place. Tailscale gives each PC a fixed private address
that does not change when the PC moves to another Wi-Fi, so it is the address used
everywhere (`SERVICE_ADDRESS`, `CONSUL_HOST`, `RABBITMQ_URL` in the env files of M6.2).

With MagicDNS on, each PC is reached by its machine name (`s1-infra`, `s2-auth`,
`s3-workers`, `s4-jobs`). The addresses themselves are never written in this repository:
they are shared in the team's private chat and go only in the git-ignored env files.

To join: install Tailscale on the PC, sign in, and accept the invitation to the team's
network (or have the PC shared with the others). `tailscale ip -4` prints the PC's address.

## The servers

| Server | Label | PC of | System | Runs | Tailscale name |
|---|---|---|---|---|---|
| S1 | `s1-infra` | Djasser | Windows | Traefik, Consul, RabbitMQ, the React app | `s1-infra` |
| S5 | `s5-notif` | Djasser | Windows | notification service and its consumer | `s1-infra` |
| S2 | `s2-auth` | Salah | Windows | auth service and its database | `s2-auth` |
| S3 | `s3-workers` | Kamel | Fedora Linux | workers service (two instances), its consumer and database | `s3-workers` |
| S4 | `s4-jobs` | Sami | Windows | jobs service, the outbox loop and its database | `s4-jobs` |

S1 and S5 share Djasser's PC: the infrastructure is not a microservice, and every
microservice still has its own machine.

S3 runs Fedora Linux, not Windows as the architecture document assumes. Docker works the
same there, but the Windows steps of M6.1 have a Linux version on S3: `firewalld` instead
of the Windows firewall, and the Docker log options in Docker's `daemon.json` instead of the
Docker Desktop settings.

## How to reach each server

Only Traefik's port 80 on S1 is for everyone. The other ports are opened in M6.1, on the
**private** network profile of the Windows firewall, and only for the addresses listed.

| Server | Port | What | Open to |
|---|---|---|---|
| S1 | 80 | Traefik: the only address of the React app and the API | everyone |
| S1 | 8081 | Traefik dashboard | the team's addresses |
| S1 | 8500 | Consul page and API | the team's addresses, S2, S3, S4 |
| S1 | 15672 | RabbitMQ management page | the team's addresses |
| S1 | 5672 | RabbitMQ (AMQP) | S2, S3, S4 |
| S2 | 8001 | auth | S1, S3, S4 |
| S3 | 8002, 8012 | workers (first and second instance) | S1, S4 |
| S4 | 8003 | jobs | S1 |
| S5 | 8004 | notifications | S1 (same PC: `localhost`) |

Database ports are never published. Once S1 runs, the Consul page is
`http://s1-infra:8500` and the entry point is `http://s1-infra`.

## Setup of each PC (M0.1)

| Check | S1/S5 (Djasser) | S2 (Salah) | S3 (Kamel) | S4 (Sami) |
|---|---|---|---|---|
| In the Tailscale network | yes | yes | yes | yes |
| Docker installed, `docker compose version` | yes: Compose v5.8.1 | yes: Compose v5.8.1, Engine 29.10.1 | yes: Compose v5.8.1, Engine 29.10.1 | yes: Compose v5.8.1 |
| Sleep turned off while plugged in | | | | |
| Pulls an image from the internet (`docker pull nginx`) | yes | yes | yes | yes |

Windows PCs use Docker Desktop (WSL2 backend). On Fedora, install Docker Engine with its
compose plugin: Fedora's default `podman` is not enough for the compose files.

To turn sleep off while plugged in: on Windows, `powercfg /change standby-timeout-ac 0` (or
Settings, Power, "When plugged in, put my device to sleep after: Never"); on Fedora,
Settings, Power, "Automatic Suspend: Off".

## Connectivity checks

**Ping** from each PC to the three others: `ping <address>` on Windows,
`ping -c 3 <address>` on Linux. Windows blocks ping by default on some PCs: allow "File and
Printer Sharing (Echo Request - ICMPv4-In)" on the private profile if a PC does not answer.

| From \ To | S1/S5 | S2 | S3 | S4 |
|---|---|---|---|---|
| S1/S5 | | ok (11 Dec 2026) | ok (11 Dec 2026) | ok (11 Dec 2026) |
| S2 | ok (11 Dec 2026, 81 to 420 ms) | | ok (11 Dec 2026, 10 to 259 ms) | ok (11 Dec 2026, 67 to 82 ms) |
| S3 | ok (11 Dec 2026) | ok (11 Dec 2026) | | ok (11 Dec 2026) |
| S4 | ok (11 Dec 2026) | ok (11 Dec 2026) | ok (11 Dec 2026) | |

**A container answers from another PC.** A ping does not prove that a container is
reachable. On Kamel's PC (S3), start a test container bound to the PC's Tailscale address:

```
docker run --rm -d --name reach-test -p <S3 address>:8002:80 nginx
```

Docker needs the address itself here, not the name. Then open `http://s3-workers:8002` in a browser on Djasser's PC (S1): the nginx welcome
page must appear. Stop it with `docker stop reach-test`. If the page does not open, open
the port on S3 for this test only with `sudo firewall-cmd --add-port=8002/tcp` (it is gone
after a reboot) and try again; if it still fails, try a phone hotspot now, not in Phase 6.

| Test | Result |
|---|---|
| Docker Desktop binds a port to the Tailscale address only | ok on S2 (11 Dec 2026): nginx on `s2-auth:8001` answers, the same port on the home network address does not |
| nginx on S4 (`s4-jobs:8003`) opened from S2 | ok (11 Dec 2026) |
| nginx on S3 (`s3-workers:8002`) opened from S1 | ok (11 Dec 2026) |
