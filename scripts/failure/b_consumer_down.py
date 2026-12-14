"""Scenario B: consumer stopped -> three events accumulate, then three notifications appear."""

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
    wait_for_queue_empty,
)

PASSWORD = "Demo-Pass-2026"


def main() -> None:
    client = ensure_user("Fail B Client", "0555900011", "client", PASSWORD)
    trade_id = ensure_trade_id()
    request_id = create_approved_request(client, trade_id, f"FAIL-B {time.time()}")

    workers = []
    for index in range(3):
        token = ensure_user(f"Fail B Worker {index}", f"05559001{20 + index}", "worker", PASSWORD)
        ensure_worker_profile(token, trade_id)
        workers.append(token)

    client_id = sql("jobs", f"select client_user_id from jobs_jobrequest where id={request_id};")
    before = int(
        sql(
            "notifications",
            "select count(*) from notifications_notification "
            f"where user_id={client_id} and kind='application.created' "
            f"and (data->>'request_id')='{request_id}';",
        )
        or "0"
    )
    compose("stop", "notifications-consumer")
    for index, token in enumerate(workers):
        status, body = api("POST", f"{JOBS}/requests/{request_id}/apply", token=token)
        print("apply", index, status)
        assert status == 201, body

    time.sleep(5)
    mid = int(
        sql(
            "notifications",
            "select count(*) from notifications_notification "
            f"where user_id={client_id} and kind='application.created' "
            f"and (data->>'request_id')='{request_id}';",
        )
        or "0"
    )
    print("notifications while consumer stopped:", mid)
    assert mid == before

    compose("start", "notifications-consumer")
    wait_for(
        lambda: int(
            sql(
                "notifications",
                "select count(*) from notifications_notification "
                f"where user_id={client_id} and kind='application.created' "
                f"and (data->>'request_id')='{request_id}';",
            )
            or "0"
        )
        >= before + 3,
        timeout=90,
        label="three notifications stored",
    )
    wait_for_queue_empty("notifications.q")
    time.sleep(5)
    actual = int(
        sql(
            "notifications",
            "select count(*) from notifications_notification "
            f"where user_id={client_id} and kind='application.created' "
            f"and (data->>'request_id')='{request_id}';",
        )
        or "0"
    )
    print("notifications after consumer start:", actual)
    assert actual == before + 3
    print("RESULT: PASS")


if __name__ == "__main__":
    try:
        main()
    finally:
        compose("start", "notifications-consumer", check=False)
