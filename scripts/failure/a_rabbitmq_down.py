"""Scenario A: RabbitMQ down -> apply still succeeds, outbox waits, then notification arrives."""

from __future__ import annotations

import time

from _common import (
    JOBS,
    api,
    compose,
    create_approved_request,
    ensure_trade_id,
    ensure_user,
    ensure_worker_profile,
    sql,
    wait_for,
)

PASSWORD = "Demo-Pass-2026"


def main() -> None:
    client = ensure_user("Fail A Client", "0555900001", "client", PASSWORD)
    worker = ensure_user("Fail A Worker", "0555900002", "worker", PASSWORD)
    trade_id = ensure_trade_id()
    ensure_worker_profile(worker, trade_id)
    request_id = create_approved_request(client, trade_id, f"FAIL-A {time.time()}")

    compose("stop", "rabbitmq")
    time.sleep(2)
    status, body = api("POST", f"{JOBS}/requests/{request_id}/apply", token=worker)
    print("apply while rabbitmq down:", status)
    assert status == 201, body

    unsent = sql("jobs", "select count(*) from jobs_outboxevent where sent_at is null;")
    print("unsent outbox rows:", unsent)
    assert int(unsent) >= 1

    compose("start", "rabbitmq")
    wait_for(
        lambda: sql("jobs", "select count(*) from jobs_outboxevent where sent_at is null;") == "0",
        timeout=120,
        label="outbox drained",
    )
    print("outbox drained")
    wait_for(
        lambda: int(
            sql(
                "notifications",
                "select count(*) from notifications_notification "
                f"where kind='application.created' and (data->>'request_id')='{request_id}';",
            )
            or "0"
        )
        >= 1,
        timeout=90,
        label="notification stored",
    )
    time.sleep(5)
    count = sql(
        "notifications",
        "select count(*) from notifications_notification "
        f"where kind='application.created' and (data->>'request_id')='{request_id}';",
    )
    print("notifications for request:", count)
    assert count == "1"
    print("RESULT: PASS")


if __name__ == "__main__":
    try:
        main()
    finally:
        compose("start", "rabbitmq", check=False)
