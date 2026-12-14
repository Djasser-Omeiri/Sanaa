# infra/env

- `servers.env.example`: the four Tailscale addresses, for the scripts of `infra/servers/`
  (M6.1).
- `s1.env.example` to `s5.env.example`: the configuration of each server (M6.2): the image
  tag, the PC's address (`SERVICE_ADDRESS`), S1's address (`CONSUL_HOST`, `RABBITMQ_URL`),
  the secrets, `ALLOWED_HOSTS` and the database password (`DATABASE_URL` is built from it in
  the compose file).

Copy each example to the same name without `.example` on its server and fill it in. The
real `*.env` files are git-ignored (the repository is public): never commit one, never paste
one in the chat. On Fedora: `chmod 600 infra/env/s3.env`.

**Owner:** Salah (tasks M6.1, M6.2).
