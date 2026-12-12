# infra/keys

The RS256 key pair of the tokens (M3.1). Make it once, from the repository root:

    python scripts/make_jwt_keys.py

It writes `jwt_private.pem` (signs the tokens: only the `auth` container gets it) and
`jwt_public.pem` (verifies them: every service gets it). `docker-compose.yml` gives them to
the containers as secrets, under `/run/secrets/`.

**Never commit these files** (`.gitignore` refuses every file of this folder except this
README, and every `*.pem`). Never paste them in a chat, an issue or a pull request. If the
private key leaks, make a new pair with `--force`: every token issued before stops working.

**Owner:** Djasser.
