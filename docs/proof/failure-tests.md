# M4.5 Failure Tests (Notifications/Outbox)

Branch: `feature/M4.5-M4.6-failure-tests-score-events`  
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
| A. RabbitMQ stopped | PASS | PASS | `POST /api/v1/requests/{id}/apply` returned `201` while RabbitMQ was stopped; jobs outbox row remained unsent (`sent_at IS NULL`), then drained after RabbitMQ restart and the `application.created` notification appeared for the request. |
| B. Notifications consumer stopped | PASS | PASS | Consumer stopped, 3 worker applies returned `201`; notification count for that request stayed unchanged while stopped, then increased by exactly 3 after consumer restart. |
| C. Both restarted mid-flow | PASS | PASS | Pipeline stopped (`rabbitmq`, `notifications-consumer`, `outbox`) during apply (`201`), then restarted; outbox event was sent, exactly 1 notification row stored, and exactly 1 distinct processed event id recorded for that event. |
| D. Poison/invalid message | PASS | PASS | Published invalid `application.created` payload (missing envelope fields) to `sanaa.events`; consumer rejected it without requeue and `dead.q` message count increased. Consumer kept working afterward (a new valid apply produced a stored notification). |
| E. Duplicate delivery (`event_id`) | PASS | PASS | Same `event_id` published twice for `application.created`; `notifications_processedevent` stored once and notification row count for that event/request was 1 (test rows cleaned). |

## Notes
- Scenario D observed `dead.q` count increasing on each run (cumulative queue depth; messages were not purged). The pass condition used was: poison publish caused dead-letter queue count to reach/increase and consumer continued processing valid events.
- Existing unrelated `workers.q` messages were observed in logs earlier; no queue purge was performed.
