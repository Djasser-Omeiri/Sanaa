"""Scenario E: same event_id delivered twice -> one notification."""

from __future__ import annotations

import time
import uuid

from _common import publish_raw, sql, wait_for, wait_for_queue_empty


def main() -> None:
    event_id = str(uuid.uuid4())
    body = {
        "event_id": event_id,
        "name": "application.created",
        "version": 1,
        "occurred_at": "2026-12-14T00:00:00+00:00",
        "data": {"request_id": 999001, "client_user_id": 990001, "worker_user_id": 990002},
    }
    publish_raw("application.created", body)
    publish_raw("application.created", body)
    wait_for(
        lambda: sql(
            "notifications",
            f"select count(*) from notifications_processedevent where event_id='{event_id}';",
        )
        == "1",
        timeout=60,
        label="processed event stored once",
    )
    wait_for_queue_empty("notifications.q")
    time.sleep(5)
    notif_count = sql(
        "notifications",
        "select count(*) from notifications_notification "
        "where kind='application.created' and (data->>'request_id')='999001' and user_id=990001;",
    )
    print("processed event rows:", "1")
    print("notification rows:", notif_count)
    assert notif_count == "1"
    sql("notifications", "delete from notifications_notification where (data->>'request_id')='999001';")
    sql("notifications", f"delete from notifications_processedevent where event_id='{event_id}';")
    print("RESULT: PASS")


if __name__ == "__main__":
    main()
