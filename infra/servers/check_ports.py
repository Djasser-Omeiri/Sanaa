"""Check the firewall rules from one PC (task M6.1): every port of the other PCs must be open
exactly when the table of docs/servers.md allows it, and the database port never.

    python infra/servers/check_ports.py --from S4          # run on S4
    python infra/servers/check_ports.py --from OTHER       # on a device outside the team
    python infra/servers/check_ports.py --from TEAM        # on an extra device of TEAM_EXTRA

The probes (probe.py) or the real containers must be running on the PCs being checked.
Prints PASS or FAIL for each port and exits with 1 when one check fails.
"""

from __future__ import annotations

import argparse
import socket
import sys

from ports import DATABASE_PORT, PCS, PORTS, load_addresses, may_connect, ports_of

TIMEOUT = 3.0  # seconds; Tailscale between two homes can be slow


def is_open(address: str, port: int) -> bool:
    try:
        with socket.create_connection((address, port), timeout=TIMEOUT):
            return True
    except OSError:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--from", dest="source", required=True, choices=PCS + ["TEAM", "OTHER"])
    parser.add_argument("--to", choices=PCS, help="check only this PC")
    args = parser.parse_args()
    addresses, _ = load_addresses()

    failures = 0
    print(f"From {args.source}:")
    print(f"  {'target':<22}{'port':<7}{'what':<32}{'expected':<10}{'got':<8}result")
    for pc in [args.to] if args.to else PCS:
        ports = ports_of(pc) + [DATABASE_PORT]
        if pc == args.source:
            # Only the ports this PC opens to itself (S5's 8004 on the PC of S1).
            ports = [p for p in ports if p != DATABASE_PORT and may_connect(pc, pc, p)]
        for port in ports:
            what = "database (never published)" if port == DATABASE_PORT else PORTS[(pc, port)][0]
            expected = may_connect(args.source, pc, port)
            got = is_open(addresses[pc], port)
            ok = expected == got
            failures += 0 if ok else 1
            print(
                f"  {pc + ' ' + addresses[pc]:<22}{port:<7}{what:<32}"
                f"{'open' if expected else 'closed':<10}{'open' if got else 'closed':<8}"
                f"{'PASS' if ok else 'FAIL'}"
            )
    print(f"\n{'All checks passed.' if not failures else f'{failures} check(s) FAILED.'}")
    if failures:
        print(
            "An 'open' that should be 'closed': the firewall of that PC lets too much in.\n"
            "A 'closed' that should be 'open': the probe is not running there, or its firewall "
            "is missing the rule."
        )
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
