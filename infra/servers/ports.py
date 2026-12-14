"""The port table of the servers (task M6.1), shared by the scripts of infra/servers/.

It is the table of docs/servers.md: who may open which port on which PC. S5 (notifications)
runs on the PC of S1, so its port 8004 is listed under S1. The firewall scripts
(firewall-windows.ps1, firewall-fedora.sh) write the same rules; change them together.

Standard library only, so it runs with any Python 3.10+ on the four PCs.
"""

from __future__ import annotations

import os
from pathlib import Path

PCS = ["S1", "S2", "S3", "S4"]
EVERYONE = "everyone"
TEAM = "team"  # the four PCs and TEAM_EXTRA

# (PC, port) -> (what, who may connect: EVERYONE, TEAM or a list of PCs)
PORTS: dict[tuple[str, int], tuple[str, object]] = {
    ("S1", 80): ("Traefik, the entry point", EVERYONE),
    ("S1", 8081): ("Traefik dashboard", TEAM),
    ("S1", 8500): ("Consul page and API", TEAM),  # the team includes S2, S3 and S4
    ("S1", 15672): ("RabbitMQ management page", TEAM),
    ("S1", 5672): ("RabbitMQ (AMQP)", ["S2", "S3", "S4"]),
    ("S1", 8004): ("notifications (S5, same PC)", ["S1"]),
    ("S2", 8001): ("auth", ["S1", "S3", "S4"]),
    ("S3", 8002): ("workers", ["S1", "S4"]),
    ("S3", 8012): ("workers, second instance", ["S1", "S4"]),
    ("S4", 8003): ("jobs", ["S1"]),
}
# Never published: a probe on it must be refused from everywhere.
DATABASE_PORT = 5432

ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / "infra" / "env" / "servers.env"


def load_addresses(path: Path = ENV_FILE) -> tuple[dict[str, str], list[str]]:
    """The address of each PC and the extra team devices, from infra/env/servers.env."""
    if not path.exists():
        raise SystemExit(
            f"{path} is missing: copy infra/env/servers.env.example to it and fill in the "
            "four addresses (`tailscale ip -4` on each PC)."
        )
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    addresses = {}
    for pc in PCS:
        address = values.get(f"{pc}_ADDRESS", "")
        if not address or "x" in address:
            raise SystemExit(f"{pc}_ADDRESS is not filled in {path}.")
        addresses[pc] = address
    extra = [a.strip() for a in values.get("TEAM_EXTRA", "").split(",") if a.strip()]
    return addresses, extra


def ports_of(pc: str) -> list[int]:
    return [port for (owner, port) in PORTS if owner == pc]


def may_connect(source: str, pc: str, port: int) -> bool:
    """True when `source` (S1..S4, TEAM for an extra team device, OTHER for anyone else)
    may open `port` on `pc`."""
    if port == DATABASE_PORT:
        return False
    allowed = PORTS[(pc, port)][1]
    if allowed == EVERYONE:
        return True
    if allowed == TEAM:
        return source in PCS or source == TEAM
    return source in allowed


def is_windows() -> bool:
    return os.name == "nt"
