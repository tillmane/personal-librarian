# Personal Librarian Agent: Phased Project Plan

Companion to [`spec.md`](spec.md). Decisions referenced below live in [`decisions/`](decisions/).

**How to use this file:** Each phase lists a status, its functional outcomes (the definition of done), and prerequisites. When a phase finishes, update its status, check off outcomes, and write a handoff note in `docs/handoffs/phase-N.md`.

Status values: `Not started` · `In progress` · `Done`

## Overview

The build runs in ten phases, from local setup (Phase 0) to deployment (Phase 9). Each phase ends with something you can run and test before moving on.

The order follows dependencies. The ingestion pipeline comes first because everything else reads from it. Bulk import comes before the feed, search, and graph views so those features can be tested against real volume.

For Claude Code, hand over one phase at a time (or one step at a time within Phase 1). Use each phase's functional outcomes as the definition of done. `CLAUDE.md` at the repo root points here, to the spec, and to the decision log.

## Phase 0: Foundations and Key Decisions

**Status:** Done

**Description:** Set up the repo, local environment, sign-in, and the project's working files. No product features yet.

**Objective:** A local stack that starts with one command, plus a written record of decisions so Claude Code isn't guessing later.

**Functional outcomes:**

- [x] Monorepo with a Next.js front end, a FastAPI backend, and a Celery worker, all starting via Docker Compose ([0009](decisions/0009-backend-runtime.md), [0010](decisions/0010-task-queue.md))
- [x] Local PostgreSQL (pgvector 0.8.0+) and Redis containers running and reachable ([0008](decisions/0008-graph-storage.md), [0011](decisions/0011-vector-store.md))
- [x] `.env.local` pattern for secrets, with nothing sensitive committed
- [x] Basic CI: lint and a placeholder test run on every PR
- [x] Clerk sign-in working for your own account, with FastAPI verifying tokens ([0012](decisions/0012-auth-provider.md)), with a `user_id` on every table and every query filtered by it ([0004](decisions/0004-multi-user-ready-staged-infrastructure.md))
- [x] Backend can reach Gemini (API key) and Claude Sonnet (Anthropic API), with model IDs in config ([0002](decisions/0002-model-versions.md), [0015](decisions/0015-sonnet-via-anthropic-api.md), superseding [0013](decisions/0013-sonnet-via-bedrock.md))
- [x] LLM calls tagged by user for cost tracking
- [x] `CLAUDE.md` reviewed and updated with actual build, test, and run commands

**Prerequisites:**

- Stack choices settled in [0008](decisions/0008-graph-storage.md)–[0013](decisions/0013-sonnet-via-bedrock.md); embedding model settled in [0001](decisions/0001-embedding-model.md)
- A Gemini API key
- An Anthropic API key with a monthly spend limit set ([0015](decisions/0015-sonnet-via-anthropic-api.md))
- A Clerk account and application
- Docker, Node 20/22, Python 3.11+, and uv or poetry installed

## Phase 1: Core Ingestion Pipeline (Single Item, Backend Only)

**Status:** In progress (Steps 1–2 done)

**Description:** Build the path from a URL, PDF, or YouTube link to a clean, validated record in the database. This is the heavy-lift engine work and the backbone for everything else.

**Objective:** Given one input, produce a stored item with metadata, summary, extracted terms and entities, and embeddings.

**Steps** (hand these to Claude Code one at a time; each is testable on its own):

1. Fetch and clean: input goes in, clean text comes out
2. Extract and validate: clean text goes in, validated Gemini JSON comes out
3. Chunk, embed, and store: everything written to the database, with chunk positions recorded

**Functional outcomes:**

- [x] Fetchers for web pages (HTTP client with headless-browser fallback), YouTube transcripts, and PDFs ([0016](decisions/0016-fetch-and-clean.md))
- [x] Readability-style content cleaning ([0016](decisions/0016-fetch-and-clean.md))
- [x] Gemini Flash extraction returning the JSON structure from the spec appendix: title, summary, taxonomy category, terms, entities, intent ([0017](decisions/0017-extraction-schema.md))
- [x] Pydantic validation of every LLM response, with prompt-injection delimiters around scraped text ([0017](decisions/0017-extraction-schema.md))
- [ ] Duplicate detection using a hash of the cleaned text plus the canonical URL
- [ ] Structure-aware chunking with a size cap for anything longer than one chunk, each chunk recording its position (character offset, page, or timestamp) ([0006](decisions/0006-chunking.md))
- [ ] Embeddings per chunk plus one summary embedding per item, stored in pgvector alongside relational metadata
- [ ] Schema split between a `content` table (cleaned text, extracted details, embeddings) and a `user_items` link table (graph and personal layers), with all content reads going through the link ([0005](decisions/0005-per-user-storage.md))
- [ ] Each item records how it arrived: backend fetch of a public URL, extension, upload, or paste
- [ ] Pytest suite using mocked LLM responses

**Prerequisites:**

- Phase 0 complete
- Final database schema for content, user items, chunks, terms, and entities
- A small set of test URLs, PDFs, and YouTube links that represent your real content

## Phase 2: Intake Surface and Async Jobs

**Status:** Not started

**Description:** Put the Catalog bar in front of the pipeline and move processing into a background queue with live status updates.

**Objective:** Paste something into the app, get an instant acknowledgment, and watch it finish without the page hanging.

**Functional outcomes:**

- [ ] Intake bar with the specified placeholder text and Catalog / Cataloging... / Cataloged button states
- [ ] API returns a job token immediately; the work runs on a background worker
- [ ] WebSocket updates pushing job status to the UI
- [ ] `Define: [Term]` prompt handling that creates a term entry directly
- [ ] Title, favicon, and source metadata displayed on completion
- [ ] Error states for failed fetches or failed extraction
- [ ] Scraped content sanitized with DOMPurify before rendering

**Prerequisites:**

- Phase 1 pipeline working end to end
- Redis and Celery configured
- Basic app shell and navigation layout (Tailwind + shadcn/ui)

## Phase 3: Reasoning Layer and Knowledge Graph Construction

**Status:** Not started

**Description:** Add Claude Sonnet as the second stage of the pipeline. It compares new content against what's already in the graph and decides how things connect.

**Objective:** Every cataloged item becomes a set of nodes and weighted, labeled edges in the graph.

**Functional outcomes:**

- [ ] Content, Entity, and Term nodes written to the Postgres graph tables through a single graph module; no graph queries outside it ([0008](decisions/0008-graph-storage.md))
- [ ] Sonnet assigns edge types (DEFINES, REFERENCES, DEPENDS_ON, CONTRADICTS, EXPLAINS) and a confidence score using a written rubric; similarity is computed from embeddings; both are stored on every edge and combined into W by a config rule ([0007](decisions/0007-edge-weights.md))
- [ ] Level 1 (W ≥ 0.75) and Level 2 (0.40 ≤ W < 0.75) classification stored on each edge
- [ ] Entity and term deduplication, so "VPP" and "Virtual Power Plant" resolve to one node
- [ ] Schema validation on Sonnet output before any graph write
- [ ] Cost and token logging per job (simple for now, formalized in Phase 9)

**Prerequisites:**

- Phases 1 and 2 complete
- Graph schema: node labels, allowed edge types, required properties
- The W combining rule and the confidence rubric written down
- A strategy for which existing nodes Sonnet sees for each new item. Sending the whole graph won't scale; a nearest-neighbor search on summary embeddings is the likely approach.

## Phase 4: Bulk Bookmark Import and Staging Zone

**Status:** Not started

**Description:** Load many items at once from a bookmark export or CSV, review them, then send them through the pipeline in a controlled batch.

**Objective:** Get a meaningful volume of your real content into the system, which the feed and graph phases need for proper testing.

**Functional outcomes:**

- [ ] Parser for Netscape HTML bookmark files and CSV link lists
- [ ] Staging table with URL, Title, Inferred Category (from folder structure), and Duplicate Status
- [ ] Multi-select filtering, batch tagging, and Skip vs. Overwrite for duplicates
- [ ] Batch dashboard showing Queued, Fetching, Extracting, Complete, and Failed counts in real time
- [ ] Application-level rate limiting on outgoing scraping and LLM calls
- [ ] Retry option for failed items

**Prerequisites:**

- Phases 1–3 stable, since bulk import multiplies any pipeline bugs
- A real bookmark export to test with
- Rate limits and daily spend caps set for both LLM providers
- Confirmation of bulk-import paywall handling (proposed: flag paywalled bookmarks for capture through the extension)

## Phase 5: Glossary and Hybrid Search

**Status:** Not started

**Description:** Build the personal dictionary and a search that blends keyword, exact term, and semantic results.

**Objective:** Find anything you've cataloged, and look up any term to see its definition and everywhere it appears.

**Functional outcomes:**

- [ ] Search combining full-text (Postgres), exact term lookup, and vector similarity, with merged ranking
- [ ] Search results grouped by item, with deep links to the matching passage, PDF page, or video timestamp
- [ ] Gemini topic sections for long transcripts (title plus start marker), shown as labels on results and backlinks
- [ ] Term Drawer showing definition, synonyms, related concepts, and backlinks to every source mentioning the term
- [ ] Glossary browse view
- [ ] Glossary views logged as a signal for the Phase 6 interest profile

**Prerequisites:**

- Terms and entities populated from Phases 1–4
- Decision on how results from the three search methods get blended (reciprocal rank fusion is a common approach)

## Phase 6: Dynamic Stack-Ranked Feed

**Status:** Not started

**Description:** Replace a plain list of items with a feed ranked by relevance, recency, and your stated goals.

**Objective:** Open the app and see the content most worth your time at the top, with a clear reason why.

**Functional outcomes:**

- [ ] Profile settings page for career focus and learning goals
- [ ] Anchor selector: Dynamic Interest Profile (default), Preset Topic, and Free-Text Focus
- [ ] Ranking using the spec formula: relevance × 0.6 + recency × 0.2 + interest alignment × 0.2
- [ ] Sonnet-generated "Why It Matters" card on each item
- [ ] Mark as Read, Adjust Weight, and Archive actions
- [ ] Background recalculation of scores when the anchor or profile changes

**Prerequisites:**

- Phases 1–5 complete, with enough content to make ranking meaningful
- Your initial goals and focus areas written out
- Decisions on the recency decay rate, how Adjust Weight feeds back into scoring, and whether item relevance uses the summary embedding, the best chunk, or a mix

## Phase 7: Knowledge Graph Visualizer and Filters

**Status:** Not started

**Description:** Build the interactive graph view. This combines spec Features 4 and 6, since the filters only make sense on top of the visualizer.

**Objective:** Explore how your content connects, and tune the view from tight to broad without reloading.

**Functional outcomes:**

- [ ] 2D force-directed graph (react-force-graph) showing Content, Entity, and Term nodes
- [ ] Clicking a node highlights neighbors and opens a detail drawer that explains each connection: an explicit relationship type or thematic similarity
- [ ] Topic cluster filters using community detection (NetworkX in a background job, results stored in Postgres)
- [ ] Depth toggle as slider presets: Level 1: Direct sets 0.75, Level 1 + 2: Broad sets 0.40, and dragging the slider elsewhere switches to Custom ([0003](decisions/0003-depth-toggle-and-slider.md))
- [ ] Weight threshold slider (0.00–1.00, steps of 0.05, default 0.75)
- [ ] Edge styling per the spec table: solid or dashed lines, opacity, spring force
- [ ] Disconnected nodes fade to 20% or hide, per user setting
- [ ] Client-side filtering so slider changes stay smooth; graph size capped or paginated
- [ ] Timing recorded for the graph payload and neighbor lookups, checked against the thresholds in [0008](decisions/0008-graph-storage.md)

**Prerequisites:**

- A populated graph from Phases 3–4
- API endpoint returning the full graph payload with precomputed scores

## Phase 8: Browser Extension and Paywall Capture

**Status:** Not started

**Description:** A Chrome extension that catalogs the page you're viewing, including content behind logins you already have.

**Objective:** One-click cataloging from the browser, which also solves most paywall cases.

**Functional outcomes:**

- [ ] Manifest V3 Chrome extension with a Catalog button
- [ ] Captures the rendered page text from the active tab and sends it to the backend
- [ ] Local HTTPS setup (mkcert) for development
- [ ] Extension signs in through Clerk, like the app, with no API keys in the extension build
- [ ] Captured content flows into the same pipeline as Phase 2 and is marked private to the capturing user ([0005](decisions/0005-per-user-storage.md))

**Prerequisites:**

- Phases 1–2 stable

## Phase 9: Hardening, Observability, and Deployment

**Status:** Not started

**Description:** Make the app reliable and deploy it beyond your laptop.

**Objective:** A stable, monitored, deployed app that meets the spec's security requirements.

**Functional outcomes:**

- [ ] LLM observability (LangSmith or Helicone) tracking cost per job and per user, latency, and extraction drift
- [ ] Graph query latency and community detection run time recorded ([0008](decisions/0008-graph-storage.md))
- [ ] Error tracking (Sentry) for queue failures and slow queries
- [ ] Playwright E2E tests for scraping fallbacks and core flows
- [ ] Encryption at rest, TLS, and secrets moved to a secret manager
- [ ] Stage 1 hosting: one small hosted environment for daily use. Staging, invite-only sign-up, and the spec's full production setup come in Stages 2 and 3 when their triggers are met ([0004](decisions/0004-multi-user-ready-staged-infrastructure.md))
- [ ] Backup and restore tested for Postgres (which includes the graph)

**Prerequisites:**

- All feature phases complete
- Hosting accounts (Vercel, AWS, managed Postgres, managed Redis, or chosen alternatives)
- A monthly budget ceiling for hosting and API usage

## Open items

Resolved spec gaps are recorded in [`decisions/`](decisions/). Still open:

| Item | Needed before |
| --- | --- |
| W combining rule and confidence rubric; cutoff tuning against real content | Phase 3 |
| Bulk-import paywall handling (proposed: flag for extension capture) | Phase 4 |
| Feed relevance source, recency decay rate, Adjust Weight feedback | Phase 6 |
| Extraction model pinned to `gemini-3.5-flash` while `gemini-3.8-flash` was unreliable; re-test 3.8 and re-run the schema tests (0002) | Phase 4 |
