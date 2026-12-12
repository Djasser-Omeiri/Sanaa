#!/bin/sh
# Starts RabbitMQ with the definitions of section 7, step 5 (task M2.3).
#
# definitions.json is committed with the placeholders __RABBITMQ_USER__ and
# __RABBITMQ_PASSWORD__, so no password is ever in the repository. They are replaced here
# from the environment, then rabbitmq.conf loads the result at startup (load_definitions).
# RabbitMQ does not create its default "guest" user when it loads definitions.
set -eu

: "${RABBITMQ_USER:?set RABBITMQ_USER in the .env file}"
: "${RABBITMQ_PASSWORD:?set RABBITMQ_PASSWORD in the .env file}"

# The values are put in a JSON file with sed: letters, digits, "-" and "_" only.
case "$RABBITMQ_USER$RABBITMQ_PASSWORD" in
  *[!A-Za-z0-9_-]*)
    echo "RABBITMQ_USER and RABBITMQ_PASSWORD may only use letters, digits, - and _" >&2
    exit 1
    ;;
esac

sed -e "s/__RABBITMQ_USER__/$RABBITMQ_USER/g" \
    -e "s/__RABBITMQ_PASSWORD__/$RABBITMQ_PASSWORD/g" \
    /etc/rabbitmq/definitions.template.json > /etc/rabbitmq/definitions.json
chmod 600 /etc/rabbitmq/definitions.json
chown rabbitmq:rabbitmq /etc/rabbitmq/definitions.json

exec docker-entrypoint.sh rabbitmq-server
