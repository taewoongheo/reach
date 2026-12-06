# Todo

Features for each step of the reach spec. Completion criteria and details live in the spec.

## S0 · Project skeleton

- [x] Backend and frontend repository structure
- [x] PostgreSQL (docker compose)
- [x] Slide document schema (Pydantic) and generated TS types
- [x] API to save and load slide documents

**Needs:** uv, FastAPI, Pydantic, PostgreSQL, Docker Compose, OpenAPI

## S1 · Slide renderer and export

- [ ] Slide document → HTML/CSS → PNG (Playwright)
- [ ] Export multiple slides as a ZIP
- [ ] Read-only preview screen

**Needs:** HTML/CSS layout, Playwright, web fonts

## S2 · Model call layer

- [ ] One place for all model calls (OpenAI-compatible format)
- [ ] SSE streaming to the frontend
- [ ] Cancel the model call when the client disconnects
- [ ] Log tokens, latency, and cost per call; aggregate per content and per stage
- [ ] Budget caps: per content, and 10,000 KRW per day
- [ ] Retry with backoff on rate limits

**Needs:** Python async/await, OpenAI-compatible API, SSE, asyncio cancellation, token pricing (input, output, cache), retries and backoff

## S3 · One-shot generation

- [ ] Generate a slide document in one model call from topic, product, persona, and character info
- [ ] Structured output with Pydantic validation; regenerate on failure (capped retries)
- [ ] Render the result to images with the S1 renderer
- [ ] Management screen for products, personas, and characters
- [ ] Prompt order: fixed shared instructions first, changing inputs last

**Needs:** structured output (JSON Schema), Pydantic validation, prompt structure and context order

## S4 · Evaluation v1

- [ ] Rubric: hook, readability, brand tone, product fact accuracy, layout
- [ ] Screen (or CLI) to score 30–50 outputs by hand
- [ ] LLM judge, and its agreement rate with my scores
- [ ] Regression check: a command that reruns the eval set and writes a report

**Needs:** rubric evaluation, LLM-as-judge, agreement metrics, pandas

## S5 · Multi-stage pipeline (LangGraph)

- [ ] LangGraph graph: analysis → draft → hook → polish → visual check
- [ ] State passed between stages: decisions, current result, reasons for edits, open issues
- [ ] Go back and fix when a check fails (capped retries)
- [ ] Pause and resume from PostgreSQL checkpoints
- [ ] Run a single stage on its own
- [ ] Produce multiple contents in parallel
- [ ] Stream progress to the screen (production canvas)
- [ ] Note what LangGraph provided and what I built myself

**Needs:** LangGraph (StateGraph, nodes, conditional edges, checkpointer, event streaming), state design

## S6 · Tool calling and visual check

- [ ] Expose agent tools as an MCP server: read document, edit document, render preview, check completion, change direction, use generated image
- [ ] Hand-written tool-calling loop inside nodes (no prebuilt agents)
- [ ] Visual check by feeding preview images back to the model (multimodal)
- [ ] Guardrails: tool call cap, product fact check, limits on what can be edited

**Needs:** tool calling, MCP server and client, multimodal input, agent loop design and guardrails

## S7 · Research and references

- [ ] Collect posts from reference accounts (images, captions); store my own past posts
- [ ] Analyze reference structure with a vision model (hook, role of each slide, format)
- [ ] Topic selection based on references and performance
- [ ] Source structure check: keep slide count, order, and roles; change topic and content
- [ ] Dedup: never use the same content twice

**Needs:** external scraping API (Apify, etc.), image storage and processing, vision model prompts, data modeling

## S8 · Publishing and performance tracking

- [ ] Register post URLs; keep the publish time and the images as posted
- [ ] Collect performance at set intervals (views, likes, comments, saves, shares)
- [ ] Refresh recent performance before each run and feed it into topic selection
- [ ] Analyze how eval scores relate to actual performance

**Needs:** scheduler (APScheduler, etc.), pandas, correlation vs. causation

## S9 · Editor and AI editing assistant (frontend)

- [ ] Slide editor: text, images, shapes, backgrounds, multiple slides, shared elements, save, undo, export
- [ ] AI editing assistant: edit by chat using the S6 tools, with streamed responses

**Needs:** React canvas editor (Konva or DOM-based), state management and undo design, streaming chat UI

## S10 · Automation and load/budget control

- [ ] Telegram bot: `/create` to start, `/posts` for past posts, completion notices
- [ ] Scheduled generation: topic selection → production → delivery via Telegram
- [ ] Job queue with two priority levels (live editing before batch production)
- [ ] Concurrency cap
- [ ] Per-content cap and 10,000 KRW daily cap wired into the queue

**Needs:** Telegram Bot API, job queue (PostgreSQL-based, etc.), scheduling and concurrency limits

## S11 · Self-serving

- [ ] Run an open model with vLLM on a RunPod GPU (check Korean quality and commercial license)
- [ ] Plug it into the model call layer (only the URL changes)
- [ ] Calculate GPU memory by hand (weights + KV cache)
- [ ] Batch production mode: queue jobs and generate them together while the GPU is on
- [ ] Compare API vs. open model quality and cost per stage; first cost × quality chart

**Needs:** RunPod, vLLM options, Hugging Face models and licenses, GPU memory math, batching and throughput, vllm bench

## S12 · Serving optimization

- [ ] Baseline: vLLM defaults and the documented recommended tuning
- [ ] Prompt order that raises the prefix cache hit rate
- [ ] Per-stage routing between API and open model, based on eval results
- [ ] Quantized models, only when they pass evaluation
- [ ] Priority on the GPU when live and batch requests share it
- [ ] One PR per change, with before/after numbers in CHANGELOG

**Needs:** prefix caching (vLLM automatic prefix caching, API prompt caching), routing, quantization (AWQ, FP8), priority scheduling

## S13 · Serving operations

- [ ] Turn the RunPod GPU on when the queue has jobs and off when done (via API)
- [ ] Measure cold start: time to start the server and load the model
- [ ] Resume from checkpoints when the GPU is reclaimed
- [ ] Tracing: link the stages, tools, and model calls of one content
- [ ] (Optional) Collect vLLM metrics

**Needs:** RunPod API, cold start, fault tolerance, OpenTelemetry or Langfuse

## S14 · Reference search (RAG, conditional)

Start only when references no longer fit in the prompt, or when having the LLM review every candidate gets too expensive. Decide from the S2 cost logs.

- [ ] Indexing: embed captions, on-slide text, analysis summaries, and format info (decide per post vs. per slide)
- [ ] Hybrid search: semantic + keyword, with account and format filters
- [ ] Reranking by relevance and performance
- [ ] Search eval: mark good references for 30–50 topics, measure recall@k, compare cost and quality with the current approach
- [ ] Find similar posts so the same content isn't copied twice
- [ ] Self-serve the embedding model and reranker (batch embedding)

**Needs:** embeddings and chunking, pgvector, PostgreSQL full-text search, rerankers, recall@k

## S15 · Video (later)

- [ ] Video editor: concatenation, multiple clips, text, images, shapes, music, timeline
- [ ] AI edits the timeline
- [ ] MP4 export

**Needs:** Remotion, ffmpeg
