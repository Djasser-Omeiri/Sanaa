"""M7.1: the parts of scripts/check_security.py that need no running stack."""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import check_security

ROOT = Path(__file__).resolve().parents[2]


def test_read_env_takes_the_values_and_skips_the_comments(tmp_path):
    env = tmp_path / ".env"
    env.write_text('# a comment\nSECRET_KEY=abc=def\n\nRABBITMQ_USER="sanaa"\nBROKEN LINE\n')
    assert check_security.read_env(env) == {"SECRET_KEY": "abc=def", "RABBITMQ_USER": "sanaa"}


def test_a_missing_env_file_gives_nothing(tmp_path):
    assert check_security.read_env(tmp_path / "missing.env") == {}


def test_secret_keys_are_recognised():
    secret = ["SECRET_KEY", "AUTH_DB_PASSWORD", "INTERNAL_SERVICE_TOKEN", "rabbitmq_password"]
    assert all(check_security.is_secret(key) for key in secret)
    assert not any(check_security.is_secret(key) for key in ["RABBITMQ_USER", "CONSUL_HOST"])


def test_the_env_examples_of_the_repository_hold_placeholders_only():
    """CI guard: a real-looking secret in an example file fails here, before any review."""
    examples = [ROOT / ".env.example", *sorted((ROOT / "infra" / "env").glob("*.env.example"))]
    found = [
        f"{path.name}: {key}"
        for path in examples
        for key, value in check_security.read_env(path).items()
        if check_security.is_secret(key) and value and "change-me" not in value
    ]
    assert found == []


def test_the_files_that_must_never_be_committed_are_ignored():
    # The same paths as point 7 of the live check, read from .gitignore by git itself.
    for path in check_security.IGNORED:
        answer = subprocess.run(
            ["git", "-C", str(ROOT), "check-ignore", "-q", "--no-index", path], check=False
        )
        assert answer.returncode == 0, f"{path} is not ignored"
