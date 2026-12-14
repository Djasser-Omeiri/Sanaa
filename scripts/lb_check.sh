#!/usr/bin/env bash
# M5.3 proof: show Traefik shares /api/v1/trades across two workers instances,
# then keeps working after one instance is stopped.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

URL="${1:-http://localhost/api/v1/trades}"
COUNT="${COUNT:-20}"

sample() {
  local label="$1"
  echo "== $label =="
  local tmp
  tmp="$(mktemp)"
  for i in $(seq 1 "$COUNT"); do
    curl -s -D - -o /dev/null "$URL" \
      | awk -F': ' 'tolower($1)=="x-served-by" {gsub("\r","",$2); print $2}'
  done | tee "$tmp" | sort | uniq -c
  echo "total: $(wc -l < "$tmp")"
  rm -f "$tmp"
}

echo "starting two workers instances..."
docker compose up -d --scale workers=2 workers >/dev/null
sleep 5

sample "before stop"
echo

echo "stopping one workers instance..."
one="$(docker compose ps -q workers | head -n 1)"
docker stop "$one" >/dev/null
sleep 12

sample "after stop (one instance down)"
echo

echo "starting workers again..."
docker compose up -d --scale workers=2 workers >/dev/null
sleep 5

sample "after restart"
