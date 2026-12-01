# Personal Librarian Agent

A personal knowledge management app that ingests articles, YouTube transcripts, PDFs, and term definitions; extracts summaries, terms, and entities; builds a knowledge graph of how items relate; and ranks a personal feed by relevance to the user's goals. Built for one user first, designed so it can open to more users later.

## Where things live

- `docs/spec.md`: requirements and system specification. What to build.
- `docs/plan.md`: phased build plan, with status and definition of done per phase. What to build next.
- `docs/decisions/`: numbered decision records (ADRs). Why things are the way they are. Start with `README.md` for the index.
- `docs/handoffs/`: one note per finished phase. What happened during the build.
- `docs/reference.md`: plain-language explainers for the tools and terms the project uses (Celery, Clerk, Docker, FastAPI, linting, Playwright, Ruff, type checking) and why the project needs them.

If the spec and a decision disagree, the decision wins. Flag the conflict so the spec can be fixed.

## Stack

- **Front end:** Next.js 16 (app router; route middleware lives in `proxy.ts`), Tailwind CSS, shadcn/ui, react-force-graph. Front end only; no business logic in Next.js API routes.
- **Backend:** Python 3.11+, FastAPI, managed with uv. WebSockets for job progress.
- **Background jobs:** Celery workers with Redis as broker.
- **Database:** PostgreSQL 16+ with pgvector 0.8.0+, via SQLAlchemy 2.0 + Alembic + psycopg 3 (0014). Holds content, user data, embeddings, and the knowledge graph (nodes and edges tables).
- **Graph analysis:** NetworkX, run in Celery jobs.
- **Auth:** Clerk (Core 3: use `<Show when="signed-in">`, not `<SignedIn>`). FastAPI verifies Clerk tokens on every request.
- **AI models** (exact IDs in config, never hardcoded):
  - Heavy-lift extraction: Gemini Flash (Gemini API)
  - Reasoning: Claude Sonnet via the Anthropic API (0015)
  - Embeddings: `gemini-embedding-2` at 1536 dimensions
- **Local environment:** Docker Compose.

## Layout

Update this section if the structure changes.

```
frontend/              Next.js app (app/, components/, lib/api.ts, proxy.ts)
backend/               FastAPI app, Celery tasks, pipeline, graph module
  app/
    config.py          all settings, model IDs, embedding dims
    auth.py            Clerk token verification, CurrentUser dependency
    models.py          ORM models; new tables use UserOwnedMixin
    scoping.py         scoped(Model, user_id): start every query here
    ingest/            fetch and clean: URL/PDF/YouTube/paste -> CleanDocument (0016)
    extraction/        Gemini extraction -> validated ExtractionResult (0017)
    llm/               GeminiClient, ClaudeClient; every call takes an LlmContext
    worker.py          Celery app
  migrations/          Alembic
  scripts/             manual tools (check_*.py make live calls; never in tests)
  testdata/            your real sample URLs and PDFs; gitignored except README
  tests/
extension/             Chrome extension (Phase 8)
docker/                container init files
docs/
docker-compose.yml
.env.example           copy to .env.local (gitignored)
```

## Rules that always apply

These come from the decision records. Don't work around them; if one blocks you, stop and ask.

- **Every record has a `user_id`, and every query filters by it.** No exceptions, including background jobs and admin scripts. (0004)
- **Content is read through the user's link.** Query `content` via `user_items`, never by owner directly. (0005)
- **Record how each item arrived:** `public_fetch`, `extension`, `upload`, or `paste`. (0005)
- **Graph access goes through the graph module only.** No graph SQL or recursive queries anywhere else. (0008)
- **Model IDs and embedding dimensionality live in config.** Always send `output_dimensionality=1536` for embeddings, including search queries. (0001, 0002)
- **Validate all LLM output with Pydantic before writing anything.** Scraped text goes inside strict delimiters in prompts. (spec §6)
- **Gemini extraction prompts contain nothing user-specific.** User context belongs only in Sonnet calls. (0005)
- **Store both `similarity` and `confidence` on every edge.** W is computed by the configured rule, not stored as the only value. (0007)
- **Tag every LLM call with user and job** for cost tracking. (0004)
- **Secrets stay server-side.** Nothing in the front-end bundle or extension build. API keys (Gemini, Anthropic, Clerk secret) live in `.env.local` or a secret manager, never in files in the repo.
- **Sanitize scraped content** with DOMPurify before rendering.
- **Outbound fetches go through `app/ingest/safety.py`** (SSRF guard, size caps, throttle). No direct httpx calls to user-supplied URLs. (0016)

## How to work

1. **Before starting**, read the current phase in `docs/plan.md` and any decisions it references. Start in plan mode and propose an approach before writing code.
2. **Work one phase at a time** (one step at a time in Phase 1), on its own branch.
3. **Tests are the definition of done.** Unit tests mock all LLM calls; no live API calls in the test suite.
4. **If the work requires going against the spec or a decision, stop and ask.** Don't improvise around it.
5. **When you make a choice that would be expensive to reverse** (schema shape, a new dependency with lock-in, a data format), write a new decision record in `docs/decisions/` using the next number, and add it to the index. Don't edit accepted decisions; write a new one that supersedes the old.
6. **As outcomes are completed**, check them off in `docs/plan.md` and update the phase status.
7. **At the end of a phase**, write `docs/handoffs/phase-N.md` (template below).

## Handoff note template

```markdown
# Phase N handoff

## Built
What now works, in a few lines.

## Differences from the plan
Anything built differently than described, and why.

## Decisions made
New decision records, by number.

## Open questions
Anything that needs a human decision before the next phase.

## Notes for next phase
Known issues, shortcuts taken, things to watch.
```

## Commands

Setup: `cp .env.example .env.local` and fill it in. Backend tooling is uv (`~/.local/bin/uv`), front end is npm.

```bash
# Whole stack (db, redis, backend :8000, worker, frontend :3000). Backend runs migrations on start.
docker compose up --build

# Backend (from backend/)
uv sync
uv run pytest                          # unit tests; DB tests need TEST_DATABASE_URL (a *_test DB)
docker compose exec backend pytest     # same, inside the stack, with the test DB available
uv run ruff check . && uv run ruff format --check .
uv run alembic upgrade head            # apply migrations
uv run alembic revision -m "message"   # new migration (review before committing)
uv run python -m scripts.check_llm --clerk-user-id <id>   # live Gemini + Claude check
docker compose exec worker python -m scripts.check_fetch  # live fetch check on testdata/
docker compose exec -T worker python -m scripts.check_extract --clerk-user-id <id>  # live extraction (costs tokens)

# Front end (from frontend/)
npm run dev
npm run lint && npm run typecheck      # run `npx next typegen` first on a fresh checkout
npm run build
```

CI (`.github/workflows/ci.yml`) runs backend lint + pytest against pgvector, and front-end lint, typecheck, and build, on every PR and push to main.
