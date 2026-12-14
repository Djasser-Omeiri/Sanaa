"""Scenario C: restart mid-flow -> no event lost, none shown twice."""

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
    client = ensure_user("Fail C Client", "0555900021", "client", PASSWORD)
    worker = ensure_user("Fail C Worker", "0555900022", "worker", PASSWORD)
    trade_id = ensure_trade_id()
    ensure_worker_profile(worker, trade_id)
    request_id = create_approved_request(client, trade_id, f"FAIL-C {time.time()}")

    compose("stop", "rabbitmq", "notifications-consumer", "outbox")
    status, body = api("POST", f"{JOBS}/requests/{request_id}/apply", token=worker)
    print("apply while pipeline stopped:", status)
    assert status == 201, body

    compose("start", "rabbitmq")
    time.sleep(5)
    compose("start", "outbox", "notifications-consumer")

    wait_for(
        lambda: sql(
            "jobs",
            "select sent_at is not null from jobs_outboxevent "
            f"where data->>'request_id'='{request_id}' and name='application.created' "
            "order by id desc limit 1;",
        )
        == "t",
        timeout=120,
        label="outbox sent",
    )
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
        timeout=120,
        label="notification stored",
    )
    time.sleep(5)
    actual = sql(
        "notifications",
        "select count(*) from notifications_notification "
        f"where kind='application.created' and (data->>'request_id')='{request_id}';",
    )
    print("notification count:", actual)
    assert actual == "1"
    event_id = sql(
        "jobs",
        "select event_id from jobs_outboxevent "
        f"where data->>'request_id'='{request_id}' and name='application.created' "
        "order by id desc limit 1;",
    )
    distinct = sql(
        "notifications",
        "select count(distinct event_id) from notifications_processedevent "
        f"where event_id = '{event_id}';",
    )
    print("distinct processed event ids:", distinct)
    assert distinct == "1"
    print("RESULT: PASS")


if __name__ == "__main__":
    try:
        main()
    finally:
        compose("start", "rabbitmq", "outbox", "notifications-consumer", check=False)
