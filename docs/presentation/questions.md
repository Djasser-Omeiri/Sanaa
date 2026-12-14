# Questions the jury may ask

Prepared by Khouloud for the oral presentation. Each answer is short enough to say in
20 to 30 seconds, and points to the file or test that proves it. The name after each
question is who should answer first (the owner of that area); anyone can add to it.

## 1. Context and the choice of microservices

**Why did you split SANAA into services? A monolith worked.** (Djasser)
The monolith did work, and it stays as the reference (tag `v1.0-monolith`, 274 tests). We
split it for three reasons: the platform reads far more than it writes, so workers and jobs
must scale apart; a notification must never slow down a request; and one auth service signs
the token that every other service trusts.

**Is a microservice architecture always better?** (Djasser)
No. It costs more: several databases, network calls that can fail, deployment on several
machines. For a small product a monolith is simpler. We did it because the project asks for
it, and we kept the layered monolith as the fallback.

**Why these four services and not more or fewer?** (Djasser)
We cut along the borders the monolith already had: users (auth), trades, profiles and
portfolio posts (workers), requests, applications and reviews (jobs), and notifications.
Each has its own data and its own owner. Splitting further would give services that always
change together.

**How did you migrate without breaking the product?** (Djasser)
One service at a time, the same public API under `/api/v1`, and the monolith tests as a
safety net. Contracts between services are JSON Schemas, and a change starts with the
schema in its own pull request.

**What did the monolith have that made the cut easy?** (Kamel)
Layers (`urls`, `apis`, `services`, `selectors`, `models`), no imports across modules and
plain ids instead of foreign keys. `import-linter` and `scripts/check_boundaries.py` keep
these rules true in CI.

## 2. Architecture

**Draw or explain the architecture.** (Djasser)
The React app only knows Traefik (S1, port 80). Traefik sends each path to auth, workers,
jobs or notifications. When a service needs an answer now, it calls another over HTTP. When
something just happened, it publishes an event to RabbitMQ. Consul registers every instance
and its health, and Traefik reads its routes from Consul. Diagrams: `docs/diagrams/`.

**Does each service really have its own database?** (Djasser)
Yes: `auth-db`, `workers-db`, `jobs-db`, `notifications-db`. No service but auth has a users
table, no foreign key crosses a service, and `check_boundaries.py` fails if a service reads
another's database.

**How does jobs show an applicant's name if it has no users table?** (Sami)
It asks auth for names and phones, and workers for profiles and scores, through
`apps/jobs/clients.py`. For a whole applicants list it uses one batch call, not one call per
applicant.

**What happens to data that belongs to two services?** (Kamel)
Only ids are shared (plain integers). The owner service gives the rest on demand through an
internal endpoint, with a JSON Schema contract tested on both sides.

**Where is the line between a direct call and an event?** (Sami)
Direct call when the answer is needed now (can this worker apply to this trade?). Event when
something happened and others may react later (an application was created, a review was
posted). The caller does not wait and does not care who listens.

## 3. Security

**How does authentication work across services?** (Djasser)
Auth signs a JWT in RS256 with its private key at login. Every other service verifies the
signature locally with the public key, so no request waits for auth. The claims are the user
id and the roles, valid 30 minutes (refresh token: 7 days).

**Why RS256 and not HS256?** (Djasser)
With HS256 every service would hold the secret that can create tokens. With RS256 only auth
holds the private key, the others hold the public key and can only check. We also have a test
that an HS256 token made with the public key is refused.

**What is the weakness of local token validation?** (Djasser)
A disabled user keeps a valid token for up to 30 minutes, because services never ask auth.
It is a known limit (`docs/security.md`, point 10). A blocklist of token ids checked by every
service would close it, and it is out of scope.

**How do services call each other safely?** (Djasser)
With a secret header (`INTERNAL_SERVICE_TOKEN`) on `/internal/...` endpoints. Traefik has no
route for `/internal`, so from outside it is a 404. From inside it is 403 without the service
token, and 403 with a user token. `scripts/check_security.py` checks all three.

**How do you protect personal data?** (Khouloud)
Phone numbers are shown only to their owner and to the client who owns the request. The exact
position of a request is shown only to that client; workers see the general area. Uploaded
photos lose their EXIF and GPS data, get random names, and are served only through a signed
link valid one hour. `test_privacy.py` in each service checks this on every endpoint.

**What protects the login from brute force?** (Salah)
Traefik rate limit: 5 logins per minute from one address, the sixth gets 429. Proof:
`check_proxy.py` prints `401 401 401 401 401 429`.

**Where are the secrets?** (Salah)
In git-ignored `.env` and `infra/env/*.env` files, and the keys in `infra/keys/` (also
ignored). `check_security.py` searches the whole git history for every secret value and finds
none. `.env.example` has `change-me` placeholders only.

**Did you check the dependencies?** (Djasser)
Yes: `pip-audit` found 7 known vulnerabilities in Django 6.1.3. We upgraded the four services
to 6.1.4 and the audit is clean. `npm audit` gives 0. We run it again before the demo.

## 4. Direct calls and failures

**What if the workers service is down when jobs calls it?** (Sami)
Jobs answers 503 with a clear message for the pages that need workers. The rest of jobs keeps
working. Timeouts are short: 1 second to connect, 3 to read.

**Why never retry a write?** (Sami)
A retry could apply the same effect twice if the first call actually succeeded but the answer
was lost. A read can be repeated safely, a write cannot.

**What happens if auth is down?** (Sami)
Nobody can log in. Users already logged in keep working until their token expires, because
services validate tokens locally.

**Is there a circuit breaker?** (Kamel)
No. We have short timeouts and clear 503 answers, which is enough at our size. A circuit
breaker is something a production system would add.

## 5. Events and RabbitMQ

**What is the outbox pattern and why use it?** (Sami)
Jobs saves the event in its own database in the same transaction as the change. A separate
loop publishes the unsent rows to RabbitMQ with publisher confirms and marks them sent. This
way an event exists only if the change was saved, and RabbitMQ can fail without breaking a
request.

**What if the outbox crashes after publishing but before marking sent?** (Sami)
The event is published twice. That is accepted: the consumer ignores a repeated `event_id`.
We aim for at-least-once delivery plus an idempotent consumer.

**How is the consumer idempotent?** (Kamel)
Each event has an `event_id`. The consumer saves it in a processed-events table with the
notification, and a repeated id changes nothing. It acknowledges the message only after the
save. Same for workers with `review.created`.

**What is the dead-letter queue for?** (Kamel)
An invalid message (missing fields) is rejected at once without requeue and goes to `dead.q`.
An unexpected failure is retried, and after 3 deliveries (`x-delivery-limit`) it goes to
`dead.q` too. The consumer keeps working. We tested a poison message: `dead.q` grew by one.

**Can you replay a dead letter?** (Kamel)
Not from a screen. It is a known limit in the report; a production system would add a replay
tool.

**Which events exist and who listens?** (Kamel)
Five events published by jobs: `application.created`, `application.confirmed`,
`application.not_selected`, `request.completed`, `review.created`. Notifications reads from
`notifications.q`, workers from `workers.q` (only `review.created`, to update the score).
The schemas are in `libs/sanaa_common/sanaa_common/contracts/events/`.

**Why is the worker's score updated by an event and not a call?** (Kamel)
So jobs does not depend on workers to finish a review. The cost is that the score changes a
moment after the review: in our test 0.44 s later. Example: (4.5 x 2 + 1) / 3 = 3.33.

**What if RabbitMQ is stopped during the demo?** (Sami)
Actions still succeed (the apply returns 201), the outbox rows wait with `sent_at` empty, and
the notifications arrive after RabbitMQ is back, exactly once. Tested twice in
`docs/proof/failure-tests.md`.

## 6. Consul, Traefik and scaling

**What does Consul do here?** (Salah)
Two things: every service registers with a `/health` check, and services find each other by
name (`discover("workers")`) instead of a written address. Only instances whose check passes
get traffic, and a dead one disappears after about a minute.

**How does Traefik know the routes?** (Salah)
From tags that each service registers in Consul (`ROUTER_RULE`, `EXTRA_TAGS`). There is no
static route file. Reviews have a rule with priority 100 so `/workers/{id}/reviews` goes to
jobs and not to workers.

**Prove that scaling works.** (Salah)
We run workers twice. 20 requests give 10 answers from each instance (header `X-Served-By`).
We stop one instance and requests keep working. See `docs/proof/m5.4-discovery.md`.

**What are the limits of this scaling?** (Kamel)
Photos live on one volume, so every instance of a service must run on the same PC. Object
storage would solve it. Also one RabbitMQ node and one database per service, no replication.

## 7. Deployment

**How are the servers organised?** (Salah)
Five logical servers on four PCs: S1 infrastructure and S5 notifications on Djasser's PC, S2
auth on Salah's, S3 workers on Kamel's, S4 jobs on Sami's. They are joined by Tailscale. One
compose file and one env file per server, started with one command.

**Why is S5 on the same PC as S1?** (Salah)
We have four PCs for five logical servers. The infrastructure is not a microservice, so each
microservice still has its own machine.

**Which ports are open?** (Salah)
Only port 80 of S1 for everyone. The other ports are opened only for the listed addresses,
and database ports are never published. The private key is only on S2.

**How do you prove it is really on several servers?** (Salah)
The Consul page with different addresses, `docker ps` on each PC, the Traefik dashboard and
the RabbitMQ page. The screenshots go in `docs/proof/`.

**What if a PC goes to sleep?** (Salah)
That service is gone: Consul removes it and the pages that need it answer 503. We turn sleep
off while plugged in on each PC.

## 8. Tests and quality

**How do you test the services separately and together?** (Khouloud)
Each service has unit tests, privacy tests and end-to-end tests of the main flow against
PostgreSQL. Contract tests check each provider and consumer against the same JSON Schema.
`docs/test-sheet.md` is the manual scenario on the running stack, step by step.

**What runs in CI?** (Khouloud)
Per service: ruff, black, import-linter, the boundary check, migrations check, pytest on
PostgreSQL 16 and the OpenAPI schema. Frontend: `npm ci`, lint, build. A workflow runs only
when its part changes.

**What did the failure tests cover?** (Sami)
Five scenarios, each run twice with all PASS: RabbitMQ stopped, consumer stopped, both
restarted mid-flow, a poison message, and a duplicate `event_id`. They use the real RabbitMQ
and the scripts in `scripts/failure/`.

## 9. Limits and future work

**What are the main limits?** (Kamel)
30-minute token after disabling a user; no replay screen for dead letters; photos on one
volume; no replication; no metrics, central logs or cache.

**What would you add for production?** (Kamel)
Object storage for photos, a dead-letter replay tool, key rotation, a token blocklist, central
logs and metrics, replicated RabbitMQ and databases.

**What would you do differently?** (Khouloud)
Write the contracts and the failure tests earlier, and put the servers up sooner, because
most late surprises came from the real network and not from the code.

## 10. Questions about the team and the process

**How did you share the work?** (Djasser)
50 tasks in 9 phases, each with one owner, one task per pull request with Djasser's review,
and one owner per service folder (see `docs/README.md`).

**What was the hardest part?** (everyone)
Make the pieces still behave well when one of them stops: the outbox and the idempotent
consumer. Each of us can tell what we saw when we stopped a part on the real servers.

## Before the oral: items to double-check

- The proof slide still has four placeholder frames: replace them with the real server
  screenshots (Consul, `docker ps` per PC, Traefik dashboard, RabbitMQ). `docs/proof/img/`
  holds local-stack screenshots for now.
- `docs/security.md` says points 2 and 9 (key only on S2, `nmap` ports) still need a run on
  the real servers, with screenshots.
- The Demo slide mentions `docs/demo-script.md`, which is not in the repository yet.
- Re-run `pip-audit` and `check_security.py` right before the demo.
