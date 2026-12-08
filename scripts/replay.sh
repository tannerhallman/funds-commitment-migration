#!/usr/bin/env bash
# Replay a rolling deploy of this checkout over the previous step.
#
#   make replay              # previous step inferred from the branch name
#   make replay PREV=main    # or name any ref
#
# 1. make seed && make migrate   -> the database is at THIS checkout's schema
# 2. make serve                  -> the PREVIOUS step's code, from a temporary worktree
#    make serve                  -> this checkout's code
# 3. scripts/smoke.py            -> both must agree on every fund and read each other's writes
#
# WARNING: step 1 drops and recreates the database in DATABASE_URL.
set -euo pipefail
set -m # each background job gets its own process group, so cleanup can kill make+uv+uvicorn

cd "$(git rev-parse --show-toplevel)"
OLD_PORT="${OLD_PORT:-8001}"
NEW_PORT="${NEW_PORT:-8002}"
PREV="${1:-}"

if [[ -z "$PREV" ]]; then
  branch="$(git rev-parse --abbrev-ref HEAD)"
  if [[ "$branch" =~ ^step-([0-9]+)- ]]; then
    n="${BASH_REMATCH[1]}"
    if (( n == 1 )); then
      PREV=main
    else
      PREV="$(git for-each-ref --format='%(refname:short)' "refs/heads/step-$((n - 1))-*" "refs/remotes/origin/step-$((n - 1))-*" | head -1)"
    fi
  else
    PREV=HEAD # on main there is no previous step: check the checkout against itself
  fi
fi
[[ -n "$PREV" ]] || { echo "could not infer the previous step; pass PREV=<ref>" >&2; exit 2; }

work="$(mktemp -d)"
pids=()
cleanup() {
  for pid in "${pids[@]:-}"; do [[ -n "$pid" ]] && kill -- "-$pid" 2>/dev/null || true; done
  git worktree remove --force "$work/prev" 2>/dev/null || true
  rm -rf "$work"
}
trap cleanup EXIT

echo "==> previous step: $PREV ($(git rev-parse --short "$PREV"))   this step: $(git rev-parse --short HEAD)"
git worktree add --quiet --detach "$work/prev" "$PREV"

echo "==> seed + migrate to this checkout's schema"
make --no-print-directory seed
make --no-print-directory migrate

echo "==> serving previous code on :$OLD_PORT and this code on :$NEW_PORT, one database"
(cd "$work/prev" && exec make --no-print-directory serve PORT="$OLD_PORT") >"$work/old.log" 2>&1 &
pids+=($!)
make --no-print-directory serve PORT="$NEW_PORT" >"$work/new.log" 2>&1 &
pids+=($!)

for port in "$OLD_PORT" "$NEW_PORT"; do
  for _ in $(seq 1 120); do
    curl -sf "http://127.0.0.1:$port/api/health" >/dev/null && continue 2
    sleep 0.5
  done
  echo "API on :$port did not come up" >&2
  tail -n 40 "$work/old.log" "$work/new.log" >&2
  exit 1
done

if ! uv run python scripts/smoke.py "http://127.0.0.1:$OLD_PORT" "http://127.0.0.1:$NEW_PORT"; then
  echo "---- previous step's server log ----" >&2
  tail -n 40 "$work/old.log" >&2
  exit 1
fi
