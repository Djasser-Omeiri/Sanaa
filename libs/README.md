# libs

`sanaa_common` (package `sanaa-common`, version 0.1.0): the only code shared by the services.
Every service installs it; nobody changes it without Djasser.

| Module | What it gives |
|---|---|
| `exceptions`, `exception_handler` | `ApplicationError`, `NotFound`, `Conflict`, `Forbidden`, `ServiceUnavailable` (503), all answered as `{"message": ...}` |
| `permissions` | `IsClient`, `IsWorker`, `IsStaff`, `token_roles(request)` (roles from the JWT) |
| `internal` | `InternalOnly` (the `X-Service-Token` door), `parse_id`, `parse_ids` |
| `calls` | `call_service(service, path, params)`: token and request id sent, 1 s / 3 s timeouts, 404 gives `None`, any failure gives 503 |
| `jwt_keys` | `verifying_key_from_file`, `signing_key_from_file` (RS256 key files, never committed) |
| `testing` | `make_token(user_id, roles)`, `auth_header(...)`, `TEST_SIMPLE_JWT`: log in in tests without an auth service. Test keys only. |
| `health`, `middleware` | `GET /health` for Consul, the request id on every response and log line |
| `models`, `pagination`, `geo`, `images`, `photo_urls` | base model, pagination, distances, photo metadata removal, signed photo links |

Install it in a virtual environment, from the repository root: `pip install -e libs/sanaa_common`.
Docker images install it themselves (the build context is the repository root).

Its tests need neither PostgreSQL nor a service: `cd libs/sanaa_common` then `python -m pytest -q`.

**Owner:** Djasser (task M2.2).
