"""Scenario D: poison message goes to dead.q; consumer keeps working."""
from __future__ import annotations

import json
import time
import uuid

from _common import JOBS, api, compose, create_approved_request, ensure_trade_id, ensure_user, ensure_worker_profile, publish_raw, run, sql, wait_for

PASSWORD = "Demo-Pass-2026"


def rabbitmqctl(*args: str) -> str:
    result = run("docker", "compose", "exec", "-T", "rabbitmq", "rabbitmqctl", "-p", "sanaa", *args)
    return result.stdout


def queue_count(name: str) -> int:
    # rabbitmqctl list_queues name messages
    out = rabbitmqctl("list_queues", "name", "messages", "-q")
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0] == name:
            return int(parts[1])
    return 0


def main() -> None:
    publish_raw("application.created", {"bad": "message"})
    wait_for(lambda: queue_count("dead.q") >= 1, timeout=60, label="dead.q receives poison message")
    print("dead.q count:", queue_count("dead.q"))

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
    count = wait_for(
        lambda: int(sql(
            "notifications",
            "select count(*) from notifications_notification "
            f"where kind='application.created' and (data->>'request_id')='{request_id}' "
            f"and user_id={client_user_id};",
        ) or "0") >= 1,
        timeout=90,
        label="consumer still stores notifications",
    )
    actual = sql("notifications", f"select count(*) from notifications_notification where kind='application.created' and (data->>'request_id')='{request_id}' and user_id={client_user_id};")
    print("notification count after poison:", actual)
    assert int(actual) >= 1
    print("RESULT: PASS")


if __name__ == "__main__":
    main()
