"""The JWT settings helpers (M2.2, section 7 step 1).

Tokens are signed with RS256. The private key exists only on the auth server; every other
service gets the public key and only verifies. Neither key file is ever committed: their
paths come from the environment (JWT_PRIVATE_KEY_FILE, JWT_PUBLIC_KEY_FILE).

    # services/workers/config/settings/base.py   (only verifies)
    SIMPLE_JWT = {
        "ALGORITHM": "RS256",
        "VERIFYING_KEY": verifying_key_from_file(env("JWT_PUBLIC_KEY_FILE")),
    }
"""

from pathlib import Path

from django.core.exceptions import ImproperlyConfigured


def _read_pem(path: str | Path | None, *, setting: str, marker: str) -> str:
    if not path:
        raise ImproperlyConfigured(f"{setting} is not set.")
    file = Path(path)
    try:
        text = file.read_text()
    except OSError as exc:
        raise ImproperlyConfigured(f"{setting}: cannot read {file} ({exc.strerror}).") from None
    if marker not in text:
        raise ImproperlyConfigured(f"{setting}: {file} is not a {marker.lower()} PEM file.")
    return text


def verifying_key_from_file(path: str | Path | None) -> str:
    """The public key (PEM text) used by every service to verify tokens."""
    return _read_pem(path, setting="JWT_PUBLIC_KEY_FILE", marker="PUBLIC KEY")


def signing_key_from_file(path: str | Path | None) -> str:
    """The private key (PEM text) used only by the auth service to sign tokens."""
    return _read_pem(path, setting="JWT_PRIVATE_KEY_FILE", marker="PRIVATE KEY")
