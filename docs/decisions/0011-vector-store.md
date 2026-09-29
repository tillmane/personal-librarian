# 0011: Vector store is pgvector

- **Status:** Accepted
- **Date:** 2026-09-29
- **Affects:** Phase 0 setup, Phase 1 storage, Phases 3 and 5–7 similarity queries

## Decision

Embeddings are stored in PostgreSQL with the pgvector extension, using HNSW indexes with cosine distance, at 1536 dimensions (0001). Every vector query filters by user.

## Rationale

- Keeps vectors next to content, the graph (0008), and user scoping in one database, with no sync between stores.
- 0001 already sized embeddings to fit pgvector's HNSW limit.

## Implementation note

Because every vector search is filtered by user, watch for filtered searches returning fewer results than requested. Use pgvector 0.8.0 or later, which added iterative index scans for this case.

## Alternatives considered

- Pinecone (a separate managed store to keep in sync with Postgres, and another bill)
