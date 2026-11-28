# reach

AI content distribution automation, from reference research to production, publishing, and performance tracking.

## Structure

```
reach/
├─ server/             Python 3.12 · FastAPI (LangGraph, MCP)
├─ web/                Next.js · React · TypeScript · Tailwind CSS
├─ bench/              Serving benchmarks and load replay scripts
├─ docs/               Specs and decision records
├─ docker-compose.yml  Local PostgreSQL
├─ todo.md             Features by step
└─ CHANGELOG.md        Before/after numbers for every change
```

## Prerequisites

- [uv](https://docs.astral.sh/uv/)
- Node.js 22 or later, pnpm (via corepack)
- Docker

## Running locally

Without a `.env`, docker compose uses its defaults: user, password, and database are all `reach`, on port 5432.

```bash
docker compose up -d db
```

```bash
cd server && uv sync && uv run uvicorn app.main:app --reload
```

The API runs on http://localhost:8000. Interactive docs are at `/docs`.

```bash
cd web && pnpm install && pnpm dev
```
