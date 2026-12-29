#!/usr/bin/env bash
# Start everything for local development. Ctrl-C stops all of it except the database.
set -euo pipefail
cd "$(dirname "$0")"

docker compose up -d --wait db
(cd server && uv sync --quiet && uv run alembic upgrade head)
(cd web && pnpm install --silent)

trap 'kill 0' EXIT
(cd server && exec uv run uvicorn app.main:app --port 8000 --reload --reload-dir app) &
(cd server && exec uv run watchfiles --filter python "python -m app.worker" app) &
(cd web && exec pnpm dev) &
wait
