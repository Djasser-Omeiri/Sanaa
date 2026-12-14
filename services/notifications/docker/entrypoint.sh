#!/bin/sh
# Entrypoint of the image (task M5.1). With SERVICE_NAME set (the HTTP service in compose), it
# registers the service in Consul with a health check on /health, runs the command (migrate,
# then gunicorn), and deregisters when the container stops (SIGTERM). Without SERVICE_NAME (the
# outbox loop, the consumers) it runs the command unchanged.
# The logic is in libs/sanaa_common/sanaa_common/consul.py, shared by every service.
set -e
exec python -m sanaa_common.consul run -- "$@"
