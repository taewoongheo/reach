# reach

AI content distribution automation, from reference research to production, publishing, and performance tracking.

## Structure

```
reach/
├─ server/             Python 3.12 · FastAPI (LangGraph, MCP)
├─ web/                Next.js · React · TypeScript · Tailwind CSS
├─ bench/              Serving benchmarks and load replay scripts
├─ docs/               Specs and decision records
├─ docker-compose.yml  Local PostgreSQL and API
└─ todo.md             Features by step
```

## Prerequisites

- [uv](https://docs.astral.sh/uv/)
- Node.js 22 or later, pnpm (via corepack)
- Docker

## Running locally

Without a `.env`, docker compose uses its defaults: user, password, and database are all `reach`, on port 5432.

```bash
docker compose up --build
```

This starts PostgreSQL and the API. The API applies pending migrations on start, runs on http://localhost:8000, and reloads when code under `server/` changes. Interactive docs are at `/docs`. `--build` is needed only the first time and after `pyproject.toml` or `uv.lock` changes.

Tests, lint, and new migrations run on the host:

```bash
cd server && uv sync && uv run pytest
```

```bash
cd web && pnpm install && pnpm dev
```

With the API running, `pnpm gen:api` in `web/` regenerates `src/lib/api.d.ts` from the API's OpenAPI spec. Run it after changing the Pydantic models, and commit the result.
