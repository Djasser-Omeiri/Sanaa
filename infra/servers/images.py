"""Build the SANAA images once, ship them to the other PCs, and prove that every server runs
the same ones (task M6.1, step 5).

    python infra/servers/images.py build         # on ONE PC, from the repository root
    python infra/servers/images.py save          # -> sanaa-ms-v1.0-ms.tar (git-ignored)
    python infra/servers/images.py load FILE     # on each other PC
    python infra/servers/images.py ids           # on every PC: the ids must be the same

The outbox loop and the two consumers use the images of jobs, notifications and workers.
The third-party images (postgres, rabbitmq, consul, traefik, nginx) are pinned in the compose
files and pulled from Docker Hub on each PC.
"""

from __future__ import annotations

import argparse
import subprocess
import sys

from ports import ROOT

TAG = "v1.0-ms"
SERVICES = ["auth", "workers", "jobs", "notifications"]


def image(name: str, tag: str) -> str:
    return f"sanaa/{name}:{tag}"


def all_images(tag: str) -> list[str]:
    return [image(name, tag) for name in SERVICES + ["frontend"]]


def call(*cmd: str) -> None:
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True, cwd=ROOT)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=["build", "save", "load", "ids"])
    parser.add_argument("file", nargs="?", help="the .tar file (load)")
    parser.add_argument("--tag", default=TAG)
    args = parser.parse_args()
    archive = f"sanaa-ms-{args.tag}.tar"

    if args.action == "build":
        for name in SERVICES:
            call("docker", "build", "-f", f"services/{name}/Dockerfile", "-t", image(name, args.tag), ".")
        call("docker", "build", "-t", image("frontend", args.tag), "frontend")
    elif args.action == "save":
        call("docker", "save", "-o", archive, *all_images(args.tag))
        print(f"\n{archive} is ready: copy it to the other PCs (a USB key or a shared folder; "
              f"Taildrop is blocked by the M6.1 firewall), then run: images.py load {archive}")
    elif args.action == "load":
        call("docker", "load", "-i", args.file or archive)
    else:
        print(f"Image ids of tag {args.tag} (compare them between the PCs):")
        for name in all_images(args.tag):
            result = subprocess.run(
                ["docker", "image", "inspect", "--format", "{{.Id}}", name],
                capture_output=True, text=True,
            )
            ident = result.stdout.strip().removeprefix("sha256:")[:12] if result.returncode == 0 else "MISSING"
            print(f"  {name:<32} {ident}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
