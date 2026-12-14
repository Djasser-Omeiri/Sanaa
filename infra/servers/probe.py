"""Test containers on the ports of one PC, to check the firewall (task M6.1).

    python infra/servers/probe.py start S3    # nginx answers on 8002, 8012 and 5432 of S3
    python infra/servers/probe.py stop S3

Each probe is published on ALL the addresses of the PC on purpose: so a connection that gets
through can only have been let through by the firewall, not by the binding. The database port
5432 gets a probe too: it must be refused from everywhere, even if a port were published by
mistake. Stop the real SANAA containers of the PC first (the ports must be free).
Then run check_ports.py from the other PCs.
"""

from __future__ import annotations

import subprocess
import sys

from ports import DATABASE_PORT, PCS, ports_of

IMAGE = "nginx:1.29.4-alpine"  # pinned, like every image of the project


def name(port: int) -> str:
    return f"sanaa-probe-{port}"


def start(pc: str) -> int:
    failed = 0
    for port in ports_of(pc) + [DATABASE_PORT]:
        subprocess.run(["docker", "rm", "-f", name(port)], capture_output=True)
        result = subprocess.run(
            ["docker", "run", "-d", "--name", name(port), "-p", f"{port}:80", IMAGE],
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            print(f"probe on {pc}:{port} started")
        else:
            failed += 1
            print(f"probe on {pc}:{port} FAILED: {result.stderr.strip()}")
            print("  (is a SANAA container still using this port? docker ps)")
    return 1 if failed else 0


def stop(pc: str) -> int:
    for port in ports_of(pc) + [DATABASE_PORT]:
        subprocess.run(["docker", "rm", "-f", name(port)], capture_output=True)
        print(f"probe on {pc}:{port} removed")
    return 0


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in ("start", "stop") or sys.argv[2] not in PCS:
        print("usage: python infra/servers/probe.py {start|stop} {S1|S2|S3|S4}")
        return 2
    return start(sys.argv[2]) if sys.argv[1] == "start" else stop(sys.argv[2])


if __name__ == "__main__":
    sys.exit(main())
