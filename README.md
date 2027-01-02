# reach

AI content automation, from reference analysis to production, verification, publishing, and performance tracking.

## Structure

```
reach/
├─ server/             Python 3.12 · FastAPI · LangGraph
│  ├─ evaluations/     Saved cases for measuring the search
│  └─ app/
│     ├─ main.py       The API
│     ├─ worker.py     The process that does the long work
│     ├─ planning/     What to make
│     │  ├─ draft/       From what others published to a topic and a script: the steps and their order
│     │  ├─ references/  Videos, comments and studies of others: collecting, reading, searching
│     │  ├─ formats/     Kinds of video that are made again and again, described as data
│     │  └─ evaluation/  How good the search and the scripts are
│     ├─ making/       From a plan to a video
│     │  ├─ pipeline/    The steps of a video and their order
│     │  ├─ ten_days/    Prompts and rules for the "10 days" series
│     │  ├─ production/  The voice, the pictures, and the clips, from paid services
│     │  ├─ video/       The edited video as data, its history, and rendering
│     │  ├─ assistant/   Editing by talking: the tools Claude gets, and the conversation
│     │  └─ assets/      Uploaded pictures, clips, and sounds
│     ├─ engine/       What both are built on
│     │  ├─ jobs/        Job queue in PostgreSQL
│     │  ├─ runs/        Doing the steps of a run one by one, and the record of it
│     │  └─ llm/         Every language model call goes through here
│     ├─ contents/     What to publish when, where it was posted, and how it did
│     └─ common/       Small helpers
├─ web/                Next.js · React · TypeScript · Tailwind CSS
│  ├─ src/features/    One folder per part of the dashboard
│  └─ scripts/         The Remotion renderer the server calls
├─ docs/               Specs and decision records
├─ docker-compose.yml  Local PostgreSQL
├─ dev.sh              Starts everything
└─ todo.md             What is built and what comes next
```

`planning/` and `making/` don't import each other, and `engine/` imports neither. A test checks that.

The browser talks only to the API. Work that takes longer than a request (planning, making pictures, rendering) is saved as a job, and the worker picks it up, so restarting the API never interrupts it.

## Prerequisites

- [uv](https://docs.astral.sh/uv/)
- Node.js 22 or later, pnpm (via corepack)
- Docker
- [Claude Code](https://code.claude.com), logged in. Language model calls run through the `claude` command.

- ffmpeg

To make real videos and not placeholders, also:

- A key for [Muse](https://dev.meta.ai) (pictures and clips) and one for [Gemini](https://aistudio.google.com/api-keys) (the voice). Copy `.env.example` to `.env` and put them there. One video costs about $1.
- [whisper.cpp](https://github.com/ggml-org/whisper.cpp) (`brew install whisper-cpp`) and one of its models, to find out when each word is said
- The character, in `data/character/`: `turnaround.png`, `face.png`, and two examples of lit muscles, `muscles-1.webp` and `muscles-2.webp`
- The two closing scenes every video shares, in `data/cta/`: `follow.webm` and `start.png`

Whatever is missing is replaced by a placeholder, except the character: with a Muse key, it has to be there.

## Running locally

```bash
./dev.sh
```

This starts PostgreSQL in Docker, applies pending migrations, and runs the API on http://localhost:8000 (interactive docs at `/docs`), the worker, and the dashboard on http://localhost:3000. The API and the worker restart when code under `server/app` changes.

Settings are listed in `server/app/config.py`. Override them with environment variables or a `.env` file in the repository root.

## Plan runs

"기획" in the menu looks for a topic by itself and writes a script about it. Nobody types a topic.

```
pick a format → draw materials → turn them into topics → find studies for every topic
  → judge the topics and choose a study for each → take the best one
  → find comments and first lines → write the script → check it → a person decides
```

- **Materials** are facts from videos that got at least twice the views their account usually gets. Every fifth run explores instead: videos with few views but many reactions, comments, and topics the model makes up.
- **A study** comes before the choice. Most topics were never tested, and a script needs a result with a number for both sides. So every topic is searched for, a model reads what was found, and only a topic with a study can be picked. The script is then written from that one study, and can't mix two of them.
- **Evidence** comes from a vector search (pgvector) over facts, comments, and first lines. The script says which text each line was made from, and code checks that every number of a study is in its source, and that the first line promises no more than the result gives.
- **A format** is data: the parts of the script, what to search for each part, and the questions a topic has to pass. There is one so far, a comparison of two ways to train. "포맷" in the menu shows what it is made of.
- **The person** approves, sends the script back, or asks for another topic. An approved script becomes a content on the calendar. Its video can't be made automatically yet.

It needs something to read first. Run these in `server/`, in this order:

```bash
uv run python -m app.planning.references formats
```

```bash
uv run python -m app.planning.references accounts
```

```bash
uv run python -m app.planning.references papers
```

```bash
uv run python -m app.planning.references comments
```

```bash
uv run python -m app.planning.references read
```

`accounts` and `comments` cost money: they use [Monid](https://monid.ai), whose `monid` command must be logged in. What was paid for is kept in `data/collected/` and never asked for twice. `read` takes the facts out with a language model, and may be stopped and started again. `read --empty` also tries those again that gave nothing.

### Measuring it

```bash
uv run python -m app.planning.evaluation search
```

This looks for the source of 105 saved cases with each way to search, and prints how often it is among the first k sources. On 1,800 sources with 14,000 facts:

| | recall@1 | recall@5 | recall@10 | recall@15 | seconds |
| --- | --- | --- | --- | --- | --- |
| embedding | 0.36 | 0.76 | 0.85 | 0.90 | 0.01 |
| hybrid (embedding + words) | 0.38 | 0.78 | 0.86 | 0.88 | 0.11 |
| hybrid + reranker | 0.53 | 0.81 | 0.90 | 0.94 | 0.34 |

A model reads every source that is found from beginning to end, about 10 facts each, and does so for every topic. With the reranker 10 sources are as good as 15 without it, so studies are searched for with it. Of comments and first lines only one line is read, so there the simplest search is the default.

The query is the topic itself: "A study compared {topic}." Queries written by a model were no better (recall of 0.87 against 0.89 in the first 30 facts), and cost a call for every topic.

```bash
uv run python -m app.planning.evaluation scripts
```

This gives a stronger model one of our scripts and one of the account the format was taken from, without saying which is which. At 50% it can only guess. At first it found the original in 79% of 28 pairs, and the reasons it gave led to the changes in the format and the prompt. After them it was 53% of 30.

## Trying the steps one at a time

A whole video costs about $1, so there are two ways to look at a part of it first:

- **Stop after a step.** Choose how far a new content goes, or press "여기까지만 실행" on a step of the canvas. The run pauses there, and goes on by one step or to the end.
- **Run one step alone.** `POST /experiments` gives a step an input, as it is or as it was in a content, and `GET /experiments?step=...` lists the results. This is only in the API, for those who work on the steps.

Stopping is also in the API: `stop_after` in `POST /runs`, and `POST /runs/{id}/go`.

## Checks

The server tests need the database running. They use a separate database, `reach_test`.

```bash
cd server && uv run pytest -n 4 && uv run ruff check . && uv run ruff format --check . && uv run pyright
```

`ruff` looks at the style and at common mistakes, and `pyright` at the types. VS Code shows the same type errors, because Pylance reads the same `pyrightconfig.json`.

```bash
cd web && pnpm check
```

After changing the API, run `pnpm gen:api` in `web/` with the API running and commit the result. It regenerates `src/lib/api.d.ts` from the OpenAPI spec.
