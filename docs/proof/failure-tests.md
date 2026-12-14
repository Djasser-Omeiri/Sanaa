# M4.5 Failure Tests (Notifications/Outbox)

Branch: `feature/M4.5-failure-tests-pr`  
Date: 2026-12-14 (local run)  
Environment: local Docker Compose stack (`docker compose ...`) with existing services running.

## Scope / constraints
- Used real RabbitMQ topology/queues (`notifications.q`, `workers.q`, `dead.q`) and real outbox/consumers.
- Did **not** purge `workers.q` (it had unrelated messages).
- Scenarios use small helper scripts under `scripts/failure/` (no secrets printed).

## Commands run (twice)
1. `python3 scripts/failure/a_rabbitmq_down.py`
2. `python3 scripts/failure/b_consumer_down.py`
3. `python3 scripts/failure/c_restart_mid_flow.py`
4. `python3 scripts/failure/d_poison_message.py`
5. `python3 scripts/failure/e_duplicate_event.py`

## Results

| Scenario | Run 1 | Run 2 | Observed |
|---|---|---|---|
| A. RabbitMQ stopped | PASS | PASS | `POST /api/v1/requests/{id}/apply` returned `201` while RabbitMQ was stopped; jobs outbox row remained unsent (`sent_at IS NULL`), then drained after RabbitMQ restart. Notification count for that request was checked as exactly `1` after a wait. |
| B. Notifications consumer stopped | PASS | PASS | Consumer stopped, 3 worker applies returned `201`; notification count for that request stayed unchanged while stopped, then reached `before + 3`. After `notifications.q` was empty and a short wait, the count was checked as exactly `before + 3`. |
| C. Both restarted mid-flow | PASS | PASS | Pipeline stopped (`rabbitmq`, `notifications-consumer`, `outbox`) during apply (`201`), then restarted; outbox event was sent, notification count was exactly `1`, and exactly 1 distinct processed event id was recorded for that event. |
| D. Poison/invalid message | PASS | PASS | Recorded `dead.q` count before publish, published invalid `application.created` payload (missing envelope fields) to `sanaa.events`; consumer rejected it without requeue immediately (same rule as M4.2) and `dead.q` became `before + 1`. Consumer kept working afterward (a new valid apply produced exactly 1 stored notification). |
| E. Duplicate delivery (`event_id`) | PASS | PASS | Same `event_id` published twice for `application.created`; `notifications_processedevent` stored once. After `notifications.q` was empty and a short wait, notification row count for that event/request was exactly `1` (test rows cleaned). |

## Notes
- `dead.q` depth is cumulative across runs (no purge). Scenario D proves the poison message by asserting `dead.q == before + 1`.
- "None shown twice" is checked by exact counts after queue drain / short settle wait (and by distinct processed event id in C / processed row count in E).
