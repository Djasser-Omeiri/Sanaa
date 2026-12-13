# scripts

`make_jwt_keys.py` makes the RS256 key pair of the tokens in `infra/keys/` (task M3.1; see
"The RS256 keys" in the root README).

`check_boundaries.py` checks that the services stay separate: no import of another
service's app, no ForeignKey, table or migration pointing at another service, no foreign app
in `INSTALLED_APPS`, no other service's database, and (with `--migrations`) a
`showmigrations` with only the service's own apps and Django's (task M3.4). CI runs it in
every Python workflow, with its tests in `tests/`.

`seed_demo.py` (the demo accounts, filled through the API, task M3.6) and `smoke.py` (the
whole user story against any address, task M7.2).

**Owner:** Djasser (tasks M3.1, M3.4, M3.6, M7.2). `seed_demo.py` and `smoke.py` come with M3.6 and M7.2.
