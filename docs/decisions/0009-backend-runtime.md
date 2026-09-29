# 0009: Backend runtime is FastAPI (Python)

- **Status:** Accepted
- **Date:** 2026-09-29
- **Affects:** Phase 0 setup, all backend phases

## Decision

The backend is a Python 3.11+ service built with FastAPI. Next.js is the front end only; it calls the FastAPI backend rather than hosting business logic in its own API routes.

## Rationale

- The ingestion pipeline is Python-heavy: PDF parsing, YouTube transcripts, readability cleaning, NetworkX (0008), and Pydantic validation.
- The test plan already uses pytest.
- FastAPI is async-native, which suits I/O-bound scraping and LLM calls, and it supports WebSockets for job progress.

## Trade-offs accepted

Two services in two languages (TypeScript front end, Python backend). Phase 0's monorepo and Docker Compose setup already assumes this.

## Alternatives considered

- Next.js API routes for everything (one language, but a weaker ecosystem for the pipeline work)
