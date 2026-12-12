"""Make the RS256 key pair of the tokens (M3.1, section 7 step 1).

    python scripts/make_jwt_keys.py            # writes infra/keys/jwt_private.pem and jwt_public.pem
    python scripts/make_jwt_keys.py --force    # replaces them (every token issued before dies)

The same as the two openssl commands of the plan, but it runs anywhere Python and the
"cryptography" package are installed (the requirements of every service have it), Windows
included. Run it from the repository root.

The private key signs the tokens: only the auth service gets it. The public key verifies
them: every service gets it. Neither file is ever committed (.gitignore), never sent in a
chat, never pasted in an issue. Each developer makes their own pair for the local stack;
the servers get the team's pair from Djasser (M6.2).
"""

import argparse
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

KEYS = Path(__file__).resolve().parent.parent / "infra" / "keys"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true", help="replace an existing pair")
    args = parser.parse_args()

    private_file, public_file = KEYS / "jwt_private.pem", KEYS / "jwt_public.pem"
    if not args.force and (private_file.exists() or public_file.exists()):
        print(f"The keys already exist in {KEYS}. Nothing was changed (use --force to replace).")
        return 1

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,  # "BEGIN PRIVATE KEY", like openssl genpkey
        serialization.NoEncryption(),
    )
    public_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )

    KEYS.mkdir(parents=True, exist_ok=True)
    private_file.write_bytes(private_pem)
    public_file.write_bytes(public_pem)
    try:
        private_file.chmod(0o600)  # owner only (no effect on Windows)
    except OSError:
        pass
    print(f"Wrote {private_file} (secret, auth only) and {public_file}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
