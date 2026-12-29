# reach

AI content automation, from reference analysis to production, verification, publishing, and performance tracking.

## Structure

```
reach/
├─ server/             Python 3.12 · FastAPI · LangGraph
│  └─ app/
│     ├─ main.py       The API
│     ├─ worker.py     The process that does the long work
│     ├─ jobs/         Job queue in PostgreSQL
│     ├─ contents/     What to publish when, and how it did
│     ├─ pipeline/     The steps of a video, their order, and the record of each run
│     ├─ planning/     Prompts and rules for the script and the scenes
│     ├─ video/        The edited video as data, its history, and rendering
│     ├─ assistant/    Editing by talking: the tools Claude gets, and the conversation
│     ├─ assets/       Uploaded pictures, clips, and sounds
│     └─ llm/          Every language model call goes through here
├─ web/                Next.js · React · TypeScript · Tailwind CSS
│  ├─ src/features/    One folder per part of the dashboard
│  └─ scripts/         The Remotion renderer the server calls
├─ docs/               Specs and decision records
├─ docker-compose.yml  Local PostgreSQL
├─ dev.sh              Starts everything
└─ todo.md             What is built and what comes next
```

The browser talks only to the API. Work that takes longer than a request (planning, rendering) is saved as a job, and the worker picks it up, so restarting the API never interrupts it.

## Prerequisites

- [uv](https://docs.astral.sh/uv/)
- Node.js 22 or later, pnpm (via corepack)
- Docker
- [Claude Code](https://code.claude.com), logged in. Language model calls run through the `claude` command.

## Running locally

```bash
./dev.sh
```

This starts PostgreSQL in Docker, applies pending migrations, and runs the API on http://localhost:8000 (interactive docs at `/docs`), the worker, and the dashboard on http://localhost:3000. The API and the worker restart when code under `server/app` changes.

Settings are listed in `server/app/config.py`. Override them with environment variables or a `.env` file in the repository root.

## Checks

The server tests need the database running. They use a separate database, `reach_test`.

```bash
cd server && uv run pytest -n 4 && uv run ruff check . && uv run ruff format --check .
```

```bash
cd web && pnpm check
```

After changing the API, run `pnpm gen:api` in `web/` with the API running and commit the result. It regenerates `src/lib/api.d.ts` from the OpenAPI spec.
