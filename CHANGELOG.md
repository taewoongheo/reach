# Changelog

Every change records its hypothesis, result, cause, and before/after numbers (cost per content, quality score). Changes that had no effect are recorded too, along with the reason.

## Unreleased

- Set up the development environment: server (uv, FastAPI, Ruff, pytest), web (Next.js, TypeScript, Tailwind CSS, ESLint), local PostgreSQL (docker compose)
- Add `todo.md` with features by step
- Bind local PostgreSQL to `127.0.0.1` so other devices on the same network cannot reach it
- Add a minimal FastAPI app (`server/app/main.py`) with `GET /health`
- Add the slide document schema (`server/app/slideshow/document.py`) and its spec (`docs/slide-document.md`): elements are defined once and placed per slide, with one class per element kind and three style layers (kind defaults, element, slide override)
