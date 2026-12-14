#!/usr/bin/env bash
# M5.3 proof: Traefik shares /api/v1/trades between two workers instances, and keeps
# answering after one instance is stopped. Run from Git Bash (Windows) or a Linux shell,
# with the stack running: bash scripts/lb_check.sh
# It prints, for each phase, the count of answers per instance (X-Served-By) and per HTTP
# status. 401 is expected: the requests carry no token, the point is which instance answered.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

URL="${1:-http://localhost/api/v1/trades}"
TRAEFIK="${TRAEFIK:-http://localhost:8081}" # the dashboard and API of Traefik (team only)
COUNT="${COUNT:-20}"
failures=0

routed() {
  # The number of workers instances Traefik routes to now. Traefik reads Consul every 5 s
  # and keeps only the instances whose health check passes, so this is what the requests see.
  curl -s "$TRAEFIK/api/http/services/workers@consulcatalog" | grep -o '"url"' | wc -l | tr -d ' '
}

wait_for() {
  # Wait (at most 90 s) until Traefik routes to $1 workers instances.
  local want="$1"
  for _ in $(seq 1 45); do
    [ "$(routed)" -eq "$want" ] && { echo "Traefik routes to $want workers instance(s)"; return 0; }
    sleep 2
  done
  echo "Traefik never routed to $want instance(s) (it routes to $(routed))"
  failures=$((failures + 1))
}

sample() {
  # Send COUNT requests; print the instances and the statuses; return the instance count.
  local label="$1" min_instances="$2" tmp
  tmp="$(mktemp)"
  for _ in $(seq 1 "$COUNT"); do
    curl -s -D - -o /dev/null "$URL" | tr -d '\r' | awk -F': ' '
      /^HTTP\// { split($0, s, " "); code = s[2] }
      tolower($1) == "x-served-by" { who = $2 }
      END { print code, (who == "" ? "(no instance)" : who) }'
  done > "$tmp"
  echo "== $label =="
  awk '{ print $2 }' "$tmp" | sort | uniq -c | sed 's/^/  instance /'
  awk '{ print $1 }' "$tmp" | sort | uniq -c | sed 's/^/  status   /'
  local instances errors
  instances="$(awk '$2 != "(no instance)" { print $2 }' "$tmp" | sort -u | wc -l | tr -d ' ')"
  errors="$(awk '$1 >= 500 || $2 == "(no instance)"' "$tmp" | wc -l | tr -d ' ')"
  rm -f "$tmp"
  if [ "$instances" -ge "$min_instances" ] && [ "$errors" -eq 0 ]; then
    echo "  PASS: $instances instance(s) answered, no error"
  else
    echo "  FAIL: $instances instance(s) answered (expected $min_instances), $errors error(s)"
    failures=$((failures + 1))
  fi
}

echo "starting two workers instances..."
docker compose up -d --scale workers=2 workers >/dev/null 2>&1
wait_for 2
sample "both instances running" 2
echo

echo "stopping one workers instance..."
one="$(docker compose ps -q workers | head -n 1)"
docker stop "$one" >/dev/null
# A clean stop leaves Consul at once (M5.1), and Traefik reads Consul every 5 s: a request
# sent in that moment can fail (502). Wait until Traefik drops the instance, then check.
wait_for 1
sample "one instance stopped" 1
echo

echo "starting it again..."
docker compose up -d --scale workers=2 workers >/dev/null 2>&1
wait_for 2
sample "after the restart" 2
echo

if [ "$failures" -eq 0 ]; then echo "All load-balancing checks pass."; else echo "$failures check(s) FAILED."; fi
exit "$failures"
