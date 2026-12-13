# services/notifications

The notifications service (tasks M4.2 and M4.3): it reads the job and review events from
RabbitMQ, stores one notification per right user in its own database, and serves each user's
notifications through the API. It verifies the tokens of auth with the public key, and it
never calls another service.

**Owner:** Kamel (tasks M4.2, M4.3, M4.5).

| | |
|---|---|
| Port | 8004 (`gunicorn`, `config.settings.prod`) |
| Database | `notifications-db` (its own PostgreSQL) |
| Public API (M4.3) | `GET /api/v1/notifications`, `GET /api/v1/notifications/unread-count`, `POST /api/v1/notifications/{id}/read`, `POST /api/v1/notifications/read-all` |
| Health | `GET /health` |

## Events and the consumer (M4.2)

The `notifications-consumer` container runs `python manage.py consume_events`
(`apps/notifications/consumer.py`). It reads the quorum queue `notifications.q` on the topic
exchange `sanaa.events`, with prefetch 10 and manual acknowledgements:

1. The message must be the envelope of section 5 (`event_id`, `name`, `version`,
   `occurred_at`, `data`), and `data` is checked against the event contract of M3.5.
2. `handle_event` saves `ProcessedEvent(event_id)` and the notifications in **one**
   transaction. A repeated `event_id` therefore creates nothing new.
3. The message is acknowledged only after that transaction commits. An unexpected failure
   rejects it with `requeue=True`; after three deliveries RabbitMQ moves it to `dead.q` through
   `sanaa.dlx`. This uses `basic.reject`, not `basic.nack`: since RabbitMQ 4.3, a nack with
   requeue does not count towards a quorum queue's delivery limit. Invalid JSON or event data
   is nacked with `requeue=False`. An unknown event name is acknowledged and logged.
4. A dropped connection is retried every two seconds. A `DatabaseError` is not rejected:
   it is raised, the connection is closed, and the consumer waits until the database answers
   before reconnecting to RabbitMQ. Reconnecting earlier would spend the message's delivery
   attempts while the database is still down. SIGTERM stops the consumer cleanly.

`Notification` stores the event name in `kind` and the event data in `data`, not a sentence:
the React app writes the text in Arabic, French or English (M4.4).

| Event | Who receives it |
|---|---|
| `application.created` | the client |
| `application.confirmed` | the worker |
| `application.not_selected` | the worker |
| `request.completed` | the client and the worker |
| `review.created` | the worker |

The same exchanges and queues are declared in `infra/rabbitmq/definitions.json` (M2.3), and
the consumer declares them too, so it can start first.

## API (M4.3)

Every endpoint needs a valid token and uses `request.user.id`; no role is required because a
client and a worker both read their own notifications. Another user's notification id gives
404, never 403, so ids cannot be probed.

| Method and path | Answer |
|---|---|
| `GET /api/v1/notifications` | the user's notifications, newest first, `DefaultPagination` (`limit`, `offset`); `?unread=true` keeps the unread ones |
| `GET /api/v1/notifications/unread-count` | `{"count": 3}` for the bell |
| `POST /api/v1/notifications/{id}/read` | the notification with `read_at` set; repeating keeps the same date |
| `POST /api/v1/notifications/read-all` | `{"updated": 2}`; only the user's unread notifications change |

The API container is behind Traefik at `/api/v1/notifications...` (task M4.3).

```
docker compose up --build -d notifications notifications-consumer
docker compose logs -f notifications-consumer     # "stored event ..." lines
docker compose stop notifications-consumer        # SIGTERM: stops after the current message
docker compose exec notifications-db psql -U notifications -d notifications \
  -c "select id, user_id, kind, read_at from notifications_notification order by id"
docker compose exec notifications-db psql -U notifications -d notifications \
  -c "select event_id, received_at from notifications_processedevent order by received_at"
```

## Commands

The API container runs `migrate` by itself at start, then gunicorn. The consumer waits for the
API to be healthy, so the tables exist. The containers have no code mount: a change needs
`docker compose up --build -d notifications notifications-consumer`.

## Tests and checks

From this folder (the shared library installed with `pip install -e ../../libs/sanaa_common`),
or with `docker compose exec notifications ...`:

```
python -m pytest -q
ruff check . && black --check . && lint-imports
python manage.py makemigrations --check --dry-run
python manage.py spectacular --validate --fail-on-warn
```

The consumer tests use a fake channel and need no RabbitMQ or PostgreSQL beyond the test
database. They check every event's recipients, the duplicate event id, an invalid message, an
unknown name, the handler failure with requeue, a database failure left for a retry, the wait
for the database before reconnecting, the topology, and the reconnect after a lost connection.
The API tests check that each user sees only their own notifications, pagination and
`unread=true`, the unread count, marking one notification once, another user's id as 404, the
absence of a role requirement, `read-all`, a missing token as 401, and the OpenAPI schema.
