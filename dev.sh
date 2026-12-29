#!/usr/bin/env bash
# Start everything for local development. Ctrl-C stops all of it except the database.
set -euo pipefail
cd "$(dirname "$0")"

docker compose up -d --wait db
(cd server && uv sync --quiet && uv run alembic upgrade head)
(cd web && pnpm install --silent)

# Give each program a process group of its own, so stopping it also stops what it started.
set -m
groups=()
start() {
  (cd "$1" && shift && exec "$@") </dev/null &
  groups+=($!)
}
stop_all() {
  for group in "${groups[@]}"; do kill -- "-$group" 2>/dev/null || true; done
  wait
}
trap stop_all EXIT
trap exit INT TERM

start server uv run uvicorn app.main:app --port 8000 --reload --reload-dir app
start server uv run watchfiles --filter python "python -m app.worker" app
start web pnpm dev

# When one program ends, stop the others too. (The bash of macOS has no `wait -n`.)
while true; do
  for group in "${groups[@]}"; do
    kill -0 "$group" 2>/dev/null || { echo "a program has stopped, see above" >&2; exit 1; }
  done
  sleep 1
done
