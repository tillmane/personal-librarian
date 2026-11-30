# 0014: ORM and migrations are SQLAlchemy 2.0, Alembic, and psycopg 3

- **Status:** Accepted
- **Date:** 2026-11-29
- **Affects:** Phase 0 schema, every later phase that touches the database, the graph module (0008)

## Decision

- Models are SQLAlchemy 2.0 declarative classes in `backend/app/models.py`.
- Schema changes are Alembic migrations in `backend/migrations/versions/`, hand-reviewed (autogenerate is a starting point, not the final word). pgvector types and indexes and Postgres-specific DDL go in migrations directly.
- The driver is psycopg 3. Phase 0 uses sync sessions everywhere: FastAPI runs sync routes in its threadpool, and Celery tasks are sync. psycopg 3 also supports async, so routes can move to async sessions later without changing drivers.
- Every table except `users` uses `UserOwnedMixin` (non-null `user_id` FK). `tests/test_scoping.py` enforces this (0004). Queries start from `app.scoping.scoped(Model, user_id)`.

## Rationale

- One ORM and one driver serve both the API and the workers, with no second data-access layer for Celery.
- Alembic is the standard migration tool for SQLAlchemy and handles raw DDL for pgvector (HNSW indexes) and the graph tables.
- The pgvector Python package integrates with SQLAlchemy column types.
- Sync-first keeps Phase 0 simple. LLM and scraping I/O happen in Celery workers, not in request handlers, so async DB access in routes isn't needed yet.

## Alternatives considered

- SQLModel (thin layer over SQLAlchemy; less control over Postgres-specific features)
- asyncpg with raw SQL (fast, but needs a separate sync path for Celery and hand-written migrations)
- Django ORM (brings a framework the stack doesn't use)
