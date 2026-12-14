"""Check one PC before the deployment (task M6.1): Docker, its start with the PC, the log
limits, the clock (of the PC and of Docker's VM) and the Tailscale address.

    python infra/servers/check_host.py --server S2

Prints PASS, WARN or FAIL per check; WARN means "look at it by hand". Exits with 1 on a FAIL.
"""

from __future__ import annotations

import argparse
import email.utils
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from ports import PCS, is_windows, load_addresses

IMAGE = "nginx:1.29.4-alpine"
MAX_CLOCK_OFFSET = 2.0  # seconds; tokens and event times depend on the clock
results: list[str] = []


def report(status: str, what: str, detail: str = "") -> None:
    results.append(status)
    print(f"  {status:<5} {what}{': ' + detail if detail else ''}")


def run(*cmd: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, capture_output=True, text=True)
    except FileNotFoundError:
        # The program is not installed, or not on the PATH (often `tailscale` on Windows).
        return subprocess.CompletedProcess(cmd, 127, "", f"{cmd[0]}: command not found on the PATH")


def check_docker() -> bool:
    info = run("docker", "info", "--format", "{{json .}}")
    if info.returncode != 0:
        report("FAIL", "Docker", "not running (start Docker Desktop, or sudo systemctl start docker)")
        return False
    data = json.loads(info.stdout)
    report("PASS", "Docker engine", f"{data.get('ServerVersion')} on {data.get('OperatingSystem')}")
    arch = data.get("Architecture", "")
    report(
        "PASS" if arch in ("x86_64", "amd64") else "WARN",
        "Architecture",
        f"{arch} (every PC must be the same, or the images must be built for each)",
    )
    compose = run("docker", "compose", "version", "--short")
    report("PASS" if compose.returncode == 0 else "FAIL", "Docker Compose", compose.stdout.strip())
    return True


def check_autostart() -> None:
    if is_windows():
        settings = Path(os.environ.get("APPDATA", "")) / "Docker" / "settings-store.json"
        if not settings.exists():
            settings = Path(os.environ.get("APPDATA", "")) / "Docker" / "settings.json"
        try:
            value = json.loads(settings.read_text(encoding="utf-8")).get("AutoStart")
        except (OSError, ValueError):
            value = None
        if value is True:
            report("PASS", "Docker Desktop starts when you sign in")
        else:
            report(
                "FAIL" if value is False else "WARN",
                "Docker Desktop start with Windows",
                "Settings, General, 'Start Docker Desktop when you sign in'",
            )
        report("WARN", "After a reboot", "someone must sign in to Windows, or Docker does not start")
    else:
        enabled = run("systemctl", "is-enabled", "docker").stdout.strip()
        report(
            "PASS" if enabled == "enabled" else "FAIL",
            "Docker starts at boot",
            enabled + ("" if enabled == "enabled" else " (sudo systemctl enable --now docker)"),
        )


def check_other_firewalls() -> None:
    # A third-party firewall (AVG, Avast, Norton...) filters at the same level as Windows and
    # can let in what the SANAA block rules forbid: found on S2 with AVG (14 Dec 2026).
    if not is_windows():
        return
    found = run(
        "powershell", "-NoProfile", "-Command",
        # productState: bits 12-15 are 1 when the product's firewall is on (0 when turned off).
        "Get-CimInstance -Namespace root/SecurityCenter2 -ClassName FirewallProduct "
        "-ErrorAction SilentlyContinue | Where-Object { (($_.productState -shr 12) -band 15) -eq 1 } "
        "| ForEach-Object { $_.displayName }",
    ).stdout.split("\n")
    names = [n.strip() for n in found if n.strip()]
    if names:
        report(
            "FAIL",
            "Other firewall",
            f"{', '.join(names)} is installed: turn its firewall part off, or the SANAA rules "
            "of Windows Firewall may be ignored (docs/servers.md, step 4)",
        )
    else:
        report("PASS", "No other firewall", "Windows Firewall alone applies the SANAA rules")


def check_logs() -> None:
    # The default log options are only visible on a new container.
    name = "sanaa-logcheck"
    run("docker", "rm", "-f", name)
    started = run("docker", "run", "-d", "--name", name, IMAGE)
    if started.returncode != 0:
        report("FAIL", "Log options", started.stderr.strip())
        return
    config = run("docker", "inspect", "-f", "{{json .HostConfig.LogConfig}}", name).stdout
    run("docker", "rm", "-f", name)
    log = json.loads(config or "{}")
    opts = log.get("Config") or {}
    good = (
        log.get("Type") == "json-file"
        and opts.get("max-size") == "10m"
        and opts.get("max-file") == "3"
    )
    report("PASS" if good else "FAIL", "Log limits (json-file, 10m, 3 files)", json.dumps(log))


def internet_time() -> float | None:
    for url in ("http://www.google.com", "http://www.cloudflare.com"):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=5) as r:
                return email.utils.parsedate_to_datetime(r.headers["Date"]).timestamp()
        except Exception:  # noqa: BLE001 (any network trouble: try the next one)
            continue
    return None


def check_clock() -> None:
    reference = internet_time()
    here = time.time()
    if reference is None:
        report("WARN", "Clock of the PC", "no internet time to compare with")
    else:
        offset = here - reference
        report(
            "PASS" if abs(offset) <= MAX_CLOCK_OFFSET else "FAIL",
            "Clock of the PC",
            f"{offset:+.1f} s from internet time",
        )
    # Docker Desktop runs in a VM whose clock can drift after the PC sleeps.
    inside = run("docker", "run", "--rm", IMAGE, "date", "+%s")
    if inside.returncode == 0:
        offset = int(inside.stdout.strip()) - time.time()
        report(
            "PASS" if abs(offset) <= MAX_CLOCK_OFFSET else "FAIL",
            "Clock inside Docker",
            f"{offset:+.1f} s from the PC" + ("" if abs(offset) <= MAX_CLOCK_OFFSET else
                                              " (restart Docker Desktop: wsl --shutdown)"),
        )


def check_address(server: str) -> None:
    addresses, _ = load_addresses()
    pc = "S1" if server == "S5" else server
    result = run("tailscale", "ip", "-4")
    mine = result.stdout.split()
    if result.returncode != 0 or not mine:
        report(
            "FAIL",
            "Tailscale",
            "tailscale ip -4 did not answer: is Tailscale running? On Windows the command is in "
            r'"C:\Program Files\Tailscale\": add that folder to the PATH, or open a new terminal',
        )
        return
    ok = addresses[pc] in mine
    report(
        "PASS" if ok else "FAIL",
        "Tailscale address",
        f"{mine[0]}" + ("" if ok else f", but infra/env/servers.env says {addresses[pc]}"),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--server", required=True, choices=PCS)
    args = parser.parse_args()
    print(f"Checks of {args.server}:")
    check_address(args.server)
    if check_docker():
        check_autostart()
        check_other_firewalls()
        check_logs()
        check_clock()
    fails = results.count("FAIL")
    print(f"\n{len(results) - fails - results.count('WARN')} PASS, "
          f"{results.count('WARN')} WARN, {fails} FAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
