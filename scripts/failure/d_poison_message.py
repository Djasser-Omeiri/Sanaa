"""Scenario D: poison message goes to dead.q immediately; consumer keeps working."""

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
    publish_raw,
    queue_count,
    sql,
    wait_for,
)

PASSWORD = "Demo-Pass-2026"


def main() -> None:
    before_dead = queue_count("dead.q")
    print("dead.q before:", before_dead)
    publish_raw("application.created", {"bad": "message"})
    wait_for(
        lambda: queue_count("dead.q") == before_dead + 1,
        timeout=60,
        label="dead.q receives poison message immediately",
    )
    after_dead = queue_count("dead.q")
    print("dead.q after:", after_dead)
    assert after_dead == before_dead + 1

    # Prove consumer still works after poison.
    client = ensure_user("Fail D Client", "0555900031", "client", PASSWORD)
    worker = ensure_user("Fail D Worker", "0555900032", "worker", PASSWORD)
    trade_id = ensure_trade_id()
    ensure_worker_profile(worker, trade_id)
    request_id = create_approved_request(client, trade_id, f"FAIL-D {time.time()}")
    status, body = api("POST", f"{JOBS}/requests/{request_id}/apply", token=worker)
    print("apply after poison:", status)
    assert status == 201, body
    client_user_id = sql("jobs", f"select client_user_id from jobs_jobrequest where id={request_id};")
    wait_for(
        lambda: int(
            sql(
                "notifications",
                "select count(*) from notifications_notification "
                f"where kind='application.created' and (data->>'request_id')='{request_id}' "
                f"and user_id={client_user_id};",
            )
            or "0"
        )
        >= 1,
        timeout=90,
        label="consumer still stores notifications",
    )
    actual = sql(
        "notifications",
        "select count(*) from notifications_notification "
        f"where kind='application.created' and (data->>'request_id')='{request_id}' "
        f"and user_id={client_user_id};",
    )
    print("notification count after poison:", actual)
    assert int(actual) == 1
    print("RESULT: PASS")


if __name__ == "__main__":
    try:
        main()
    finally:
        compose("start", "notifications-consumer", check=False)
