# scripts

`make_jwt_keys.py` makes the RS256 key pair of the tokens in `infra/keys/` (task M3.1; see
"The RS256 keys" in the root README).

`check_boundaries.py` checks that the services stay separate: no import of another
service's app, no ForeignKey, table or migration pointing at another service, no foreign app
in `INSTALLED_APPS`, no other service's database, and (with `--migrations`) a
`showmigrations` with only the service's own apps and Django's (task M3.4). Since M5.4 it also
fails on the address of a service written in the code or in a compose file (they find each
other in Consul; only Consul's own address may be written). CI runs it in every Python
workflow, with its tests in `tests/`.

`check_discovery.py` checks discovery on the running stack (task M5.4): with two workers
instances (started with `docs/proof/m5.4-two-workers.yml`), jobs uses them in turn, keeps
working when one is stopped or crashes, and answers 503 with the message when none passes.
It starts the containers again at the end. Steps in its first lines.

`check_proxy.py` checks the proxy rules of M5.5 against a running stack (`--base` for another
address): CORS only for the allowed origin, the security headers, `/internal` closed (404) and
the login rate limit (the sixth login in a minute gets 429).

`check_security.py` runs the live part of the security checklist (task M7.1,
`docs/security.md`) on the local stack after `seed_demo.py`: the private key only in auth,
roles and owners through Traefik, `/internal` from outside and from inside, RabbitMQ's `guest`
refused, no secret of `.env` in git, then `check_proxy.py`. It changes no data.

`seed_demo.py` fills an empty stack with the demo data through the public API, like the React
app: `create_staff` on auth, then the accounts, the worker profiles, the approved portfolio
posts and seven requests in every state (task M3.6). Running it twice changes nothing. It
needs only Python: `python scripts/seed_demo.py` (`--api` for another address,
`--skip-staff` when the staff account exists already).

`smoke.py` (the whole user story against any address, task M7.2).

**Owner:** Djasser (tasks M3.1, M3.4, M3.6, M5.5, M7.1, M7.2); `check_discovery.py` and rule 6 of
`check_boundaries.py`: Sami (task M5.4). `smoke.py` comes with M7.2.
