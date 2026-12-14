"""Tests of scripts/check_boundaries.py (task M3.4).

Each test builds a small fake repository with two services, plants one violation and
checks that the script reports it. The last test runs the script on the real repository.

    python -m pytest -q scripts/tests -p no:django
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import check_boundaries

SETTINGS = 'INSTALLED_APPS = ["django.contrib.auth", "rest_framework", "apps.{app}"]\n'
COMPOSE = """services:
  jobs:
    environment:
      DATABASE_URL: postgres://jobs:x@{jobs_db}:5432/jobs
  workers:
    environment:
      DATABASE_URL: postgres://workers:x@workers-db:5432/workers
"""


def write(path: Path, text: str = "") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def repo(tmp_path):
    """jobs (apps: jobs, reviews) and workers (app: workers), clean."""
    for service, apps in {"jobs": ["jobs", "reviews"], "workers": ["workers"]}.items():
        base = tmp_path / "services" / service
        write(base / "manage.py")
        write(base / "config" / "settings" / "base.py", SETTINGS.format(app=apps[0]))
        for app in apps:
            write(base / "apps" / app / "__init__.py")
            write(base / "apps" / app / "models.py", "from django.db import models\n")
    write(tmp_path / "services" / "notifications" / "README.md", "not a service yet\n")
    write(tmp_path / "docker-compose.yml", COMPOSE.format(jobs_db="jobs-db"))
    return tmp_path


def problems(root, **kwargs):
    return [str(p) for p in check_boundaries.run(root, kwargs.get("only"), False)]


def test_a_clean_repository_passes(repo):
    assert problems(repo) == []
    assert check_boundaries.find_services(repo) == {
        "jobs": {"jobs", "reviews"},
        "workers": {"workers"},
    }


@pytest.mark.parametrize(
    "line",
    [
        "from apps.workers.models import WorkerProfile\n",
        "import apps.workers.services\n",
        "from apps import workers\n",
        "import workers\n",
    ],
)
def test_an_import_of_another_service_fails(repo, line):
    write(repo / "services/jobs/apps/jobs/clients.py", line)
    found = problems(repo)
    assert len(found) == 1
    assert "services/jobs/apps/jobs/clients.py:1" in found[0]
    assert "an app of the workers service" in found[0]


def test_removing_the_import_makes_it_pass_again(repo):
    bad = write(repo / "services/jobs/apps/jobs/clients.py", "from apps.workers import models\n")
    assert problems(repo)
    bad.write_text("from apps.jobs import models\n", encoding="utf-8")
    assert problems(repo) == []


def test_imports_inside_the_own_service_pass(repo):
    write(
        repo / "services/jobs/apps/reviews/services.py",
        "from apps.jobs import selectors\nfrom apps.reviews.models import Review\n"
        "from sanaa_common import calls\nimport django\n",
    )
    assert problems(repo) == []


def test_a_foreign_key_to_another_service_fails(repo):
    write(
        repo / "services/jobs/apps/jobs/models.py",
        "from django.db import models\n\n\nclass Application(models.Model):\n"
        '    worker = models.ForeignKey("workers.WorkerProfile", on_delete=models.CASCADE)\n',
    )
    [found] = problems(repo)
    assert "ForeignKey to workers.WorkerProfile" in found and ":5:" in found


def test_a_foreign_key_inside_the_service_passes(repo):
    write(
        repo / "services/jobs/apps/reviews/models.py",
        "from django.db import models\n\n\nclass Review(models.Model):\n"
        '    request = models.OneToOneField("jobs.JobRequest", on_delete=models.CASCADE)\n'
        '    parent = models.ForeignKey("self", null=True, on_delete=models.CASCADE)\n',
    )
    assert problems(repo) == []


def test_a_relation_in_a_migration_fails(repo):
    write(
        repo / "services/jobs/apps/jobs/migrations/0009_bad.py",
        "from django.db import migrations, models\n\n\nclass Migration(migrations.Migration):\n"
        '    dependencies = [("jobs", "0008"), ("workers", "0004_score")]\n'
        "    operations = [migrations.AddField(\n"
        '        "application", "worker",\n'
        '        models.ManyToManyField(to="workers.trade"),\n'
        "    )]\n",
    )
    found = problems(repo)
    assert any("migration depends on workers" in p for p in found)
    assert any("ManyToManyField to workers.trade" in p for p in found)


def test_a_user_foreign_key_outside_auth_fails(repo):
    write(
        repo / "services/jobs/apps/jobs/models.py",
        "from django.conf import settings\nfrom django.db import models\n\n\n"
        "class JobRequest(models.Model):\n"
        "    client = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)\n",
    )
    [found] = problems(repo)
    assert "AUTH_USER_MODEL" in found and "auth service" in found


def test_a_table_of_another_service_fails(repo):
    write(
        repo / "services/jobs/apps/jobs/models.py",
        "from django.db import models\n\n\nclass Copy(models.Model):\n"
        "    class Meta:\n"
        '        db_table = "workers_workerprofile"\n',
    )
    [found] = problems(repo)
    assert 'db_table "workers_workerprofile" belongs to the workers service' in found


def test_get_model_on_another_service_fails(repo):
    write(
        repo / "services/jobs/apps/jobs/migrations/0010_data.py",
        'def forwards(apps, schema_editor):\n    apps.get_model("workers", "Trade")\n',
    )
    [found] = problems(repo)
    assert "get_model on workers" in found


def test_installed_apps_with_an_app_that_is_not_in_the_folder_fails(repo):
    write(
        repo / "services/jobs/config/settings/base.py",
        'INSTALLED_APPS = ["django.contrib.auth", "apps.jobs", "apps.workers"]\n',
    )
    [found] = problems(repo)
    assert "INSTALLED_APPS lists apps.workers, which is not in jobs/apps/" in found


def test_installed_apps_added_in_another_settings_file_are_checked(repo):
    write(repo / "services/jobs/config/settings/dev.py", 'INSTALLED_APPS += ["apps.accounts"]\n')
    [found] = problems(repo)
    assert "apps.accounts" in found and "dev.py" in found


def test_reading_the_database_of_another_service_fails(repo):
    write(repo / "docker-compose.yml", COMPOSE.format(jobs_db="workers-db"))
    [found] = problems(repo)
    assert "the jobs service reads the database of the workers service (workers-db)" in found


def test_a_per_server_env_file_is_checked(repo):
    write(
        repo / "infra/env/jobs.env.example",
        "SECRET_KEY=change-me\nDATABASE_URL=postgres://jobs:x@workers-db:5432/workers\n",
    )
    [found] = problems(repo)
    assert "infra/env/jobs.env.example:2" in found


def test_only_the_selected_service_is_checked(repo):
    write(repo / "services/workers/apps/workers/views.py", "from apps.jobs import models\n")
    assert problems(repo, only=["jobs"]) == []
    assert len(problems(repo, only=["workers"])) == 1


# ---- rule 6 (M5.4): no address of a service in the code or in a compose file ----
COMPOSE_WITH_PORTS = """services:
  jobs:
    command: gunicorn config.wsgi:application --bind 0.0.0.0:8003
    environment:
      DATABASE_URL: postgres://jobs:${{JOBS_DB_PASSWORD}}@jobs-db:5432/jobs
      RABBITMQ_URL: amqp://sanaa:${{RABBITMQ_PASSWORD}}@rabbitmq:5672/sanaa
      ALLOWED_HOSTS: localhost,127.0.0.1,jobs
      SERVICE_NAME: jobs
      SERVICE_PORT: "8003"
      CONSUL_HOST: consul
{extra}
    ports:
      - "8003:8003"
    healthcheck:
      test: ["CMD", "python", "-c", "urlopen('http://localhost:8003/health')"]
  workers:
    environment:
      DATABASE_URL: postgres://workers:x@workers-db:5432/workers
      SERVICE_PORT: "8002"
  consul:
    image: hashicorp/consul:2.1.1
    ports:
      - "8500:8500"
    healthcheck:
      test: ["CMD", "consul", "members", "-http-addr=http://consul:8500"]
"""


def test_binds_ports_databases_consul_and_a_self_health_check_are_not_addresses(repo):
    write(repo / "docker-compose.yml", COMPOSE_WITH_PORTS.format(extra=""))
    write(repo / "services/jobs/config/settings/base.py", 'CONSUL_HOST = "consul"\n')
    assert problems(repo) == []


@pytest.mark.parametrize(
    "line",
    [
        "      WORKERS_URL: http://workers:8002",
        "      WORKERS_URL: http://workers",
        "      UPSTREAM: workers:8002",
        "      WORKERS_URL: http://localhost:8002",
        "      WORKERS_URL: http://127.0.0.1:8002/api",
    ],
)
def test_a_service_address_in_a_compose_file_fails(repo, line):
    write(repo / "docker-compose.yml", COMPOSE_WITH_PORTS.format(extra=line))
    [found] = problems(repo)
    assert "docker-compose.yml:" in found and "jobs: " in found
    assert "find it in Consul" in found or "find the service in Consul" in found


def test_a_health_check_of_another_service_port_fails(repo):
    compose = COMPOSE_WITH_PORTS.format(extra="").replace(
        "http://localhost:8003/health", "http://localhost:8002/health"
    )
    write(repo / "docker-compose.yml", compose)
    [found] = problems(repo)
    assert "localhost:8002" in found


@pytest.mark.parametrize(
    "code",
    [
        'SERVICE_URLS = {"auth": env("AUTH_URL", default="http://localhost:8001")}\n',
        'WORKERS = "http://workers:8002"\n',
        'requests.get(f"http://workers/internal/users")\n',
    ],
)
def test_a_service_address_in_the_code_fails(repo, code):
    # workers listens on 8001 here, so localhost:8001 is the port of a service
    write(repo / "docker-compose.yml", COMPOSE_WITH_PORTS.format(extra="").replace("8002", "8001"))
    write(repo / "services/jobs/config/settings/base.py", SETTINGS.format(app="jobs") + code)
    [found] = problems(repo)
    assert "services/jobs/config/settings/base.py:2" in found


def test_the_shared_library_is_checked_and_tests_and_comments_are_not(repo):
    write(repo / "docker-compose.yml", COMPOSE_WITH_PORTS.format(extra=""))
    write(repo / "services/jobs/apps/jobs/tests/test_clients.py", 'URL = "http://workers:8002"\n')
    write(repo / "services/jobs/conftest.py", 'URL = "http://workers:8002"\n')
    write(repo / "services/jobs/apps/jobs/clients.py", "# was http://workers:8002 before M5.4\n")
    assert problems(repo) == []
    write(repo / "libs/sanaa_common/sanaa_common/calls.py", 'URL = "http://workers:8002"\n')
    [found] = problems(repo)
    assert "libs/sanaa_common/sanaa_common/calls.py:1" in found


def test_addresses_reads_urls_and_host_port():
    found = list(check_boundaries.addresses("a http://u:p@workers:8002/x b auth:8001 c 8003:8003"))
    assert found == [
        ("workers", "8002", "http://u:p@workers:8002"),
        ("auth", "8001", "auth:8001"),
        ("8003", "8003", "8003:8003"),
    ]


def test_the_command_line_exit_code(repo, capsys):
    assert check_boundaries.main(["--root", str(repo)]) == 0
    write(repo / "services/jobs/apps/jobs/clients.py", "import apps.workers\n")
    assert check_boundaries.main(["--root", str(repo)]) == 1
    assert "1 problem(s)" in capsys.readouterr().out


def test_the_real_repository_passes():
    assert check_boundaries.run(check_boundaries.ROOT, None, False) == []
