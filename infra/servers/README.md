# infra/servers

The scripts that prepare the four PCs and prove it (task M6.1). The steps, the port table and
the results are in [`docs/servers.md`](../../docs/servers.md#prepare-the-servers-m61).

| File | Run on | What |
|---|---|---|
| `../env/servers.env.example` | every PC | copy to `infra/env/servers.env` (git-ignored) with the four Tailscale addresses |
| `ports.py` | (library) | the port table: who may open which port on which PC |
| `firewall-windows.ps1` | S1, S2, S4 (Administrator) | the Windows firewall rules of the PC; `-Remove` undoes them |
| `firewall-fedora.sh` | S3 (`sudo`) | the same for Fedora: `DOCKER-USER` and `firewalld`; `install` keeps them after a reboot |
| `daemon.json` | S3 | the Docker log limits (`/etc/docker/daemon.json`); on Windows, the same lines in Docker Desktop |
| `check_host.py` | every PC | Docker, its start with the PC, log limits, clocks, Tailscale address |
| `probe.py` | the PC being tested | nginx test containers on its ports and on 5432 |
| `check_ports.py` | the other PCs | every port open or closed as the table says: PASS or FAIL |
| `images.py` | one PC, then every PC | build, save and load the `v1.0-ms` images, and compare their ids |

The scripts use only Python's standard library (Python 3.10 or newer).

**Owner:** Salah (task M6.1).
