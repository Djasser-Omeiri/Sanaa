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

Only Traefik's port 80 on S1 is for everyone. The other ports are opened in M6.1 by the
scripts of `infra/servers/`, only for the addresses listed; every other incoming connection is
blocked (see "Prepare the servers" below).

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

## Prepare the servers (M6.1)

Every step below is done on each PC by its owner; the scripts are in `infra/servers/`
(see its README). First, on every PC: `git pull`, then copy
`infra/env/servers.env.example` to `infra/env/servers.env` and fill in the four Tailscale
addresses (the same file on the four PCs; it is git-ignored).

### 1. Docker starts with the PC

- Windows (S1, S2, S4): Docker Desktop, Settings, General: "Start Docker Desktop when you sign
  in". Docker Desktop only starts once someone signs in to Windows: after a reboot, sign in.
- Fedora (S3): `sudo systemctl enable --now docker containerd`.

### 2. Log limits (10 MB, 3 files)

- Windows: Docker Desktop, Settings, Docker Engine: add these lines to the JSON, then "Apply &
  restart":
  `"log-driver": "json-file", "log-opts": { "max-size": "10m", "max-file": "3" }`
- Fedora: put the content of `infra/servers/daemon.json` in `/etc/docker/daemon.json` (merge it
  if the file exists), then `sudo systemctl restart docker`.

The limits apply to containers created afterwards: recreate the running ones
(`docker compose up -d --force-recreate`).

### 3. Clocks

- Windows: Settings, Time & language, Date & time: "Set time automatically" on, then "Sync now"
  (or, as Administrator, `w32tm /resync`).
- Fedora: `timedatectl` must show "System clock synchronized: yes" (`sudo timedatectl set-ntp true`).
- Docker Desktop's VM can drift after the PC sleeps: `check_host.py` compares it too; fix it with
  `wsl --shutdown` and a restart of Docker Desktop.

### 4. Firewall

- S1 (with S5), S2, S4, in PowerShell **as Administrator**, from the repository root:
  `powershell -ExecutionPolicy Bypass -File infra\servers\firewall-windows.ps1 -Server S2`
  (S1 or S4 on the other PCs). The script turns the firewall on with incoming connections
  blocked by default, disables Docker Desktop's own "allow everything" rules, and adds one rule
  per port of the PC for the allowed addresses only (group "SANAA"). `-Remove` undoes it.
  Tailscale for Windows adds its own rule, `Tailscale-In`, which allows **every** port from
  every Tailscale address, and recreates it each time it starts. Block rules always win over
  allow rules in Windows Firewall, so the script also adds block rules, for the Tailscale
  addresses only: each restricted port is blocked for the other addresses, and every TCP port
  that is not in the PC's table is blocked (the database included). Found in the first test
  run (14 Dec 2026): without them, 5432 and S1's 8004 answered from every PC.
  A **third-party firewall** (AVG, Avast, Norton...) must have its firewall part turned off:
  it filters at the same level as Windows and can let in what the SANAA block rules forbid
  (found on S2 with AVG: 5432 answered from S4 although the block rule was in place).
  `check_host.py` reports it as "Other firewall".
- S3: `sudo bash infra/servers/firewall-fedora.sh install`. Docker's published ports pass before
  firewalld's zones on Linux, so the script filters in Docker's `DOCKER-USER` chain (and adds
  the same rule in firewalld); `install` re-applies the rules after every reboot.
  `status` shows them, `remove` undoes them.

In the compose files of M6.2, every published port is also bound to the PC's own Tailscale
address (`<address>:8003:8003`), so the home network never reaches it.

### 5. Images

Built once on one PC, tagged `v1.0-ms`, and copied to the others, so every server runs the
same images: `python infra/servers/images.py build`, then `save` (a `sanaa-ms-v1.0-ms.tar`
file, git-ignored), copied to the other PCs, then `python infra/servers/images.py load sanaa-ms-v1.0-ms.tar` on each PC.
`python infra/servers/images.py ids` must print the same ids on the four PCs.

How to copy the file: Taildrop (`tailscale file cp`) only works between devices of the same
Tailscale account ("peer is owned by a different user"), and the firewall blocks its port
anyway. Port 8001 of S2 is open to S1, S3 and S4 and unused until auth is deployed, so S2
serves the file there for a few minutes: on S2, in the folder of the file,
`python -m http.server 8001 --bind <S2 address>`; on each other PC,
`curl.exe -o sanaa-ms-v1.0-ms.tar http://<S2 address>:8001/sanaa-ms-v1.0-ms.tar` (`curl` on
Fedora). Compare the SHA-256 of the file on both sides (`Get-FileHash` on Windows,
`sha256sum` on Fedora), then stop the server with Ctrl+C. A USB key works too.

### 6. No updates before the demo

No Windows, Fedora or Docker Desktop update during the week before the demo: Windows Update,
"Pause updates" for 1 week; Docker Desktop, Settings, Software updates: "Automatically check
for updates" off; Fedora: no `dnf upgrade`.

### Results

`python infra/servers/check_host.py --server SN` on each PC:

| Check | S1/S5 (Djasser) | S2 (Salah) | S3 (Kamel) | S4 (Sami) |
|---|---|---|---|---|
| Docker starts with the PC | Yes| Yes| Yes| Yes|
| Log limits (json-file, 10m, 3) | Yes| Yes| Yes| Yes|
| Clock of the PC (offset) | Yes| Yes| Yes| Yes|
| Clock inside Docker (offset) | Yes| Yes| Yes| Yes|
| Updates paused until after the demo | Yes| Yes| Yes| Yes|
| Firewall script applied | Yes| Yes| Yes| Yes|
| Image ids of `v1.0-ms` identical | Yes| Yes| Yes| Yes|

`python infra/servers/probe.py start SN` on the PC being tested, then
`python infra/servers/check_ports.py --from SM` on each other PC (all PASS):

| From \ To | S1/S5 | S2 | S3 | S4 |
|---|---|---|---|---|
| S1/S5 | | PASS| PASS| PASS |
| S2 | PASS| | PASS| PASS|
| S3 | PASS| PASS| | PASS|
| S4 | PASS| PASS| PASS| |
| Outside the team (`--from OTHER`) | | | | |

The two checks the task names: from S4, S3:8002 answers and S3:5432 is refused; from outside
the team, only S1:80 answers (`nmap -Pn -p 1-65535 <address>` on each PC shows only that port).
