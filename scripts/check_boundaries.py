"""Check that the services stay separate (task M3.4).

    python scripts/check_boundaries.py                      # every service
    python scripts/check_boundaries.py --service jobs       # one service
    python scripts/check_boundaries.py --service jobs --migrations
                                    # also run "manage.py showmigrations" (needs a database)

It fails (exit code 1) and names the file and the line when:

1. a service imports the app of another service (for example jobs imports apps.workers);
2. a model or a migration points at a table of another service: a ForeignKey,
   OneToOneField or ManyToManyField to another service's app (or to AUTH_USER_MODEL
   outside auth), a db_table with another service's prefix, a migration dependency or an
   apps.get_model() on another service's app;
3. INSTALLED_APPS lists an app that is not in the service's own apps/ folder;
4. a service reads a DATABASE_URL whose host is the database of another service
   (docker-compose.yml and the per-server files infra/compose/*.yml, infra/env/*);
5. with --migrations: "manage.py showmigrations" lists an app that is neither the
   service's own nor one of Django's;
6. the address of a service is written in the code (of a service or of libs/sanaa_common,
   tests excepted) or in a compose file (task M5.4): a URL or "host:port" whose host is a
   service name (http://workers:8002), or localhost / 127.0.0.1 with the port of a service.
   The services find each other in Consul; only Consul's own address may be written. A
   server's own bind (0.0.0.0:8002), a published port ("8002:8002"), SERVICE_PORT and a
   container's health check of its own port are not addresses of another service.

Only the standard library is used, so it runs before anything is installed.
"""

from __future__ import annotations

import argparse
import ast
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Django's own apps that may appear in INSTALLED_APPS and in showmigrations.
DJANGO_APPS = {"admin", "auth", "contenttypes", "sessions", "messages", "staticfiles"}
RELATION_FIELDS = {"ForeignKey", "OneToOneField", "ManyToManyField"}
# The service that owns the users: only it may point a field at AUTH_USER_MODEL.
USERS_SERVICE = "auth"


@dataclass(frozen=True)
class Problem:
    path: Path
    line: int
    message: str

    def __str__(self) -> str:
        where = self.path.relative_to(ROOT) if self.path.is_relative_to(ROOT) else self.path
        return f"{where}:{self.line}: {self.message}"


def find_services(root: Path) -> dict[str, set[str]]:
    """{service name: its own app names}, for every services/<name>/ that has a manage.py."""
    services = {}
    for folder in sorted((root / "services").iterdir()):
        if not (folder / "manage.py").is_file():
            continue  # a service that is still only a README
        apps_dir = folder / "apps"
        own = (
            {
                app.name
                for app in apps_dir.iterdir()
                if app.is_dir() and (app / "__init__.py").is_file()
            }
            if apps_dir.is_dir()
            else set()
        )
        services[folder.name] = own
    return services


def python_files(folder: Path):
    for path in sorted(folder.rglob("*.py")):
        if any(part in {".venv", "venv", "node_modules", "__pycache__"} for part in path.parts):
            continue
        yield path


def label_of(target: str) -> str | None:
    """'workers.WorkerProfile' -> 'workers'; 'self' or 'Trade' -> None."""
    return target.split(".", 1)[0] if "." in target else None


def check_python(service: str, own: set[str], foreign: dict[str, str], path: Path):
    """Rules 1 and 2 for one file. foreign = {app name: the service that owns it}."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError as error:
        yield Problem(path, error.lineno or 1, f"cannot be read: {error.msg}")
        return

    def foreign_app(name: str) -> str | None:
        return name if name in foreign and name not in own else None

    for node in ast.walk(tree):
        # 1. imports: "import apps.workers", "from apps.workers import x",
        #    "from apps import workers", "import workers".
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                app = parts[1] if parts[0] == "apps" and len(parts) > 1 else parts[0]
                if foreign_app(app):
                    yield Problem(
                        path,
                        node.lineno,
                        f"imports {alias.name}, an app of the {foreign[app]} service",
                    )
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            parts = node.module.split(".")
            if parts[0] == "apps" and len(parts) == 1:
                apps = [alias.name for alias in node.names]
            else:
                apps = [parts[1] if parts[0] == "apps" and len(parts) > 1 else parts[0]]
            for app in apps:
                if foreign_app(app):
                    yield Problem(
                        path,
                        node.lineno,
                        f"imports from {node.module}, an app of the {foreign[app]} service",
                    )

        elif isinstance(node, ast.Call):
            name = getattr(node.func, "attr", None) or getattr(node.func, "id", None)

            # 2a. relation fields: models.ForeignKey("workers.WorkerProfile", ...),
            #     to="accounts.user", or settings.AUTH_USER_MODEL outside auth.
            if name in RELATION_FIELDS:
                targets = list(node.args[:1]) + [k.value for k in node.keywords if k.arg == "to"]
                for target in targets:
                    if isinstance(target, ast.Constant) and isinstance(target.value, str):
                        app = label_of(target.value)
                        if app and foreign_app(app):
                            yield Problem(
                                path,
                                node.lineno,
                                f"{name} to {target.value}, a table of the "
                                f"{foreign[app]} service (keep a plain id instead)",
                            )
                    elif (
                        isinstance(target, ast.Attribute)
                        and target.attr == "AUTH_USER_MODEL"
                        and service != USERS_SERVICE
                    ):
                        yield Problem(
                            path,
                            node.lineno,
                            f"{name} to AUTH_USER_MODEL: the users live in the "
                            f"{USERS_SERVICE} service (keep a plain user id instead)",
                        )

            # 2b. apps.get_model("workers", "Trade") / get_model("workers.Trade")
            elif name == "get_model" and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    app = first.value.split(".", 1)[0]
                    if foreign_app(app):
                        yield Problem(
                            path,
                            node.lineno,
                            f"get_model on {first.value}, an app of the {foreign[app]} service",
                        )

            # 2c. migrations.swappable_dependency(settings.AUTH_USER_MODEL) outside auth
            elif name == "swappable_dependency" and service != USERS_SERVICE:
                yield Problem(
                    path,
                    node.lineno,
                    f"depends on AUTH_USER_MODEL: the users live in the {USERS_SERVICE} service",
                )

        # 2d. db_table = "workers_trade" in a Meta class, or "db_table": "..." in a migration
        elif isinstance(node, ast.Assign):
            if any(getattr(t, "id", None) == "db_table" for t in node.targets):
                yield from check_table(path, node.lineno, node.value, own, foreign)
        elif isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if isinstance(key, ast.Constant) and key.value == "db_table":
                    yield from check_table(path, node.lineno, value, own, foreign)

        # 2e. migration dependencies: dependencies = [("workers", "0001_initial")]
        if (
            isinstance(node, ast.Assign)
            and any(getattr(t, "id", None) == "dependencies" for t in node.targets)
            and isinstance(node.value, (ast.List, ast.Tuple))
        ):
            for item in node.value.elts:
                first = item.elts[0] if isinstance(item, ast.Tuple) and item.elts else None
                if (
                    isinstance(first, ast.Constant)
                    and isinstance(first.value, str)
                    and foreign_app(first.value)
                ):
                    yield Problem(
                        path,
                        item.lineno,
                        f"migration depends on {first.value}, an app of the "
                        f"{foreign[first.value]} service",
                    )


def check_table(path, line, value, own, foreign):
    if not (isinstance(value, ast.Constant) and isinstance(value.value, str)):
        return
    table = value.value
    for app, service in foreign.items():
        if app not in own and table.startswith(f"{app}_"):
            yield Problem(path, line, f'db_table "{table}" belongs to the {service} service')


def check_installed_apps(service_dir: Path, own: set[str], foreign: dict[str, str]):
    """Rule 3: every project app in INSTALLED_APPS is a folder of this service."""
    settings = service_dir / "config" / "settings"
    for path in sorted(settings.glob("*.py")) if settings.is_dir() else []:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                names = [getattr(target, "id", None) for target in node.targets]
            elif isinstance(node, ast.AugAssign):
                names = [getattr(node.target, "id", None)]
            else:
                continue
            if "INSTALLED_APPS" not in names:
                continue
            for item in ast.walk(node.value):
                if not (isinstance(item, ast.Constant) and isinstance(item.value, str)):
                    continue
                name = item.value
                app = name.split(".")[1] if name.startswith("apps.") and "." in name else None
                if app is not None and app not in own:
                    yield Problem(
                        path,
                        item.lineno,
                        f"INSTALLED_APPS lists {name}, which is not in {service_dir.name}/apps/",
                    )
                elif app is None and name in foreign and name not in own:
                    yield Problem(
                        path,
                        item.lineno,
                        f"INSTALLED_APPS lists {name}, an app of the {foreign[name]} service",
                    )


DB_URL = re.compile(r"DATABASE_URL\s*[:=]\s*[\"']?([a-z][a-z0-9+.-]*://[^\s\"']+)")


def database_host(url: str) -> str | None:
    match = re.match(r"[a-z][a-z0-9+.-]*://(?:[^@/]*@)?([^:/?]+)", url)
    return match.group(1) if match else None


def compose_database_urls(path: Path):
    """(service, line, url) for each DATABASE_URL under services: in a compose file.

    A small reader for the indented YAML of our compose files: the service is the last
    two-space key under "services:".
    """
    service, in_services = None, False
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent == 0:
            in_services = line.startswith("services:")
            service = None
            continue
        if in_services and indent == 2 and line.rstrip().endswith(":"):
            service = line.strip()[:-1]
        match = DB_URL.search(line)
        if in_services and service and match:
            yield service, number, match.group(1)


def env_database_urls(path: Path, names: set[str]):
    """(service, line, url) for a file like infra/env/jobs.env(.example): the service is
    the first word of the file name that is a service name."""
    stem = path.name.split(".")[0]
    service = next((part for part in re.split(r"[-_]", stem) if part in names), None)
    if service is None:
        return
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        match = DB_URL.search(line)
        if match and not line.lstrip().startswith("#"):
            yield service, number, match.group(1)


def check_databases(root: Path, names: set[str], selected: set[str]):
    """Rule 4: a service's DATABASE_URL host is never <other service>-db."""
    sources = []
    for path in [root / "docker-compose.yml", *sorted((root / "infra" / "compose").glob("*.yml"))]:
        if path.is_file():
            sources += [(path, *entry) for entry in compose_database_urls(path)]
    env_dir = root / "infra" / "env"
    for path in sorted(env_dir.glob("*")) if env_dir.is_dir() else []:
        if path.is_file() and path.name != "README.md":
            sources += [(path, *entry) for entry in env_database_urls(path, names)]

    for path, service, line, url in sources:
        if service not in names or service not in selected:
            continue
        host = database_host(url)
        owner = host[: -len("-db")] if host and host.endswith("-db") else None
        if owner and owner != service and owner in names:
            yield Problem(
                path,
                line,
                f"the {service} service reads the database of the {owner} service ({host})",
            )


# ---- rule 6 (M5.4): no address of a service in the code or in a compose file ----
URL = re.compile(
    r"\b[a-z][a-z0-9+.-]*://(?:[^@/\s\"'`]*@)?(?P<host>[a-z0-9_.-]+)(?::(?P<port>\d+))?",
    re.IGNORECASE,
)
HOST_PORT = re.compile(
    r"(?<![\w.@/:-])(?P<host>[a-z0-9][a-z0-9_.-]*):(?P<port>\d{2,5})\b", re.IGNORECASE
)
SERVICE_PORT = re.compile(r"""\bSERVICE_PORT\s*[:=]\s*["']?(\d+)""")
LOCAL_HOSTS = {"localhost", "127.0.0.1"}


def addresses(line: str):
    """(host, port or None, text) for each URL or host:port written on a line."""
    for match in URL.finditer(line):
        yield match.group("host").lower(), match.group("port"), match.group(0)
    rest = URL.sub(" ", line)  # a URL's own "user:password@" or "host:port" is read once
    for match in HOST_PORT.finditer(rest):
        yield match.group("host").lower(), match.group("port"), match.group(0)


def compose_paths(root: Path) -> list[Path]:
    paths = sorted(root.glob("docker-compose*.yml")) + sorted(root.glob("compose*.yml"))
    return paths + sorted((root / "infra" / "compose").glob("*.yml"))


def compose_lines(path: Path):
    """(service block or None, line number, line) for each line under services:."""
    service, in_services = None, False
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        if indent == 0:
            in_services, service = line.startswith("services:"), None
            continue
        if in_services and indent == 2 and line.rstrip().endswith(":"):
            service = line.strip()[:-1]
            continue
        if in_services:
            yield service, number, line


def service_ports(root: Path) -> dict[str, str]:
    """{compose block: its SERVICE_PORT} over every compose file (M5.1 sets one per service)."""
    ports = {}
    for path in compose_paths(root):
        for block, _, line in compose_lines(path):
            match = SERVICE_PORT.search(line)
            if match and block:
                ports[block] = match.group(1)
    return ports


def address_problem(host: str, port: str | None, text: str, names: set[str], ports: set[str]):
    if host in names:
        return f"the address of the {host} service is written ({text}): find it in Consul"
    if host in LOCAL_HOSTS and port in ports:
        return f"a service port on {host} is written ({text}): find the service in Consul"
    return None


def is_test_file(path: Path) -> bool:
    return "tests" in path.parts or path.name.startswith("test_") or path.name == "conftest.py"


def code_lines(path: Path):
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.lstrip().startswith("#"):
            yield number, line


def check_addresses(root: Path, names: set[str], selected: set[str]):
    """Rule 6: the services find each other in Consul; no address of theirs is written."""
    own_port = service_ports(root)
    ports = set(own_port.values())
    for path in compose_paths(root):
        for block, number, line in compose_lines(path):
            if block in names and block not in selected:
                continue
            for host, port, text in addresses(line):
                if host in LOCAL_HOSTS and port is not None and port == own_port.get(block):
                    continue  # the container checks itself (its health check)
                message = address_problem(host, port, text, names, ports)
                if message:
                    yield Problem(path, number, f"{block}: {message}" if block else message)
    folders = [root / "services" / name for name in sorted(selected)]
    folders.append(root / "libs" / "sanaa_common" / "sanaa_common")
    for folder in folders:
        if not folder.is_dir():
            continue
        for path in python_files(folder):
            if is_test_file(path.relative_to(folder)):
                continue
            for number, line in code_lines(path):
                for host, port, text in addresses(line):
                    message = address_problem(host, port, text, names, ports)
                    if message:
                        yield Problem(path, number, message)


def check_showmigrations(service_dir: Path, own: set[str]):
    """Rule 5: showmigrations lists only the service's own apps and Django's."""
    result = subprocess.run(
        [sys.executable, "manage.py", "showmigrations", "--list"],
        cwd=service_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        yield Problem(service_dir / "manage.py", 1, f"showmigrations failed:\n{result.stderr}")
        return
    labels = [line.strip() for line in result.stdout.splitlines() if line and not line[0].isspace()]
    for label in labels:
        if label not in own and label not in DJANGO_APPS:
            yield Problem(service_dir / "manage.py", 1, f"showmigrations lists {label}")


def run(root: Path, selected: list[str] | None, migrations: bool) -> list[Problem]:
    services = find_services(root)
    unknown = [name for name in selected or [] if name not in services]
    if unknown:
        raise SystemExit(f"unknown service: {', '.join(unknown)} (known: {', '.join(services)})")
    chosen = selected or list(services)

    owner_of = {app: name for name, apps in services.items() for app in apps}
    problems: list[Problem] = []
    for name in chosen:
        folder, own = root / "services" / name, services[name]
        foreign = {app: svc for app, svc in owner_of.items() if svc != name}
        for path in python_files(folder):
            problems += check_python(name, own, foreign, path)
        problems += check_installed_apps(folder, own, foreign)
        if migrations:
            problems += check_showmigrations(folder, own)
    problems += check_databases(root, set(services), set(chosen))
    problems += check_addresses(root, set(services), set(chosen))
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check that the services stay separate.")
    parser.add_argument("--service", action="append", help="check only this service (repeatable)")
    parser.add_argument(
        "--migrations",
        action="store_true",
        help="also run manage.py showmigrations in each service (needs a database)",
    )
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    problems = run(args.root.resolve(), args.service, args.migrations)
    checked = ", ".join(args.service or find_services(args.root.resolve()))
    if problems:
        print(f"Service boundaries: {len(problems)} problem(s) in {checked}:")
        for problem in problems:
            print(f"  {problem}")
        return 1
    print(f"Service boundaries: OK ({checked}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
