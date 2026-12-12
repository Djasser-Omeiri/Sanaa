# infra/rabbitmq

The RabbitMQ setup (`rabbitmq:4.4.1-management`), loaded at startup.

- `definitions.json`: the `sanaa` user and virtual host, the topic exchange `sanaa.events`,
  the fanout exchange `sanaa.dlx`, and the quorum queues `notifications.q`, `workers.q`
  (both with `x-delivery-limit` 3 and the dead-letter exchange `sanaa.dlx`) and `dead.q`,
  with the bindings of section 7, step 5 of the architecture document. The user and the
  password are placeholders: no secret is committed.
- `entrypoint.sh`: fills the placeholders from `RABBITMQ_USER` and `RABBITMQ_PASSWORD`, then
  starts RabbitMQ. RabbitMQ does not create its own user when it loads definitions, so the
  user has to be in the file; the default `guest` user never exists.
- `rabbitmq.conf`: `load_definitions`, so the queues exist before any service runs.

A consumer that declares these queues must use exactly the same arguments, or RabbitMQ
refuses the declaration: change this file and the consumer together.

**Owner:** Salah (task M2.3).
