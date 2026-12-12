#!/usr/bin/env bash
# M2.4: tell a CI workflow whether its part of the repository changed.
#
#   .github/scripts/changed.sh '<extended regex of paths>'
#
# Writes run=true or run=false to $GITHUB_OUTPUT (or prints it when run by hand).
# It answers run=true when it cannot tell (a manual run, the first push of a branch,
# a commit that is not in the clone): running the checks for nothing is better than
# skipping them by mistake.
set -euo pipefail

pattern="$1"
event="${EVENT:-manual}"
base="${BASE:-}"
head="${HEAD:-HEAD}"
out="${GITHUB_OUTPUT:-/dev/stdout}"

answer() {
  echo "run=$1" >> "$out"
  echo "changed for this workflow: $1 ($2)" >&2
}

if [ "$event" = "workflow_dispatch" ] || [ "$event" = "manual" ]; then
  answer true "manual run"; exit 0
fi
if [ -z "$base" ] || [ "$base" = "0000000000000000000000000000000000000000" ]; then
  answer true "no commit to compare with"; exit 0
fi
if ! files=$(git diff --name-only "$base...$head" 2>/dev/null); then
  answer true "cannot compare $base with $head"; exit 0
fi

if printf '%s\n' "$files" | grep -Eq "$pattern"; then
  answer true "$(printf '%s\n' "$files" | grep -E "$pattern" | head -3 | paste -sd ' ' -)"
else
  answer false "none of the changed files match"
fi
