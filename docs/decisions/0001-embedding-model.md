# 0001: Embedding model

- **Status:** Accepted
- **Date:** 2026-09-28
- **Affects:** Phase 0 schema, Phase 1 pipeline, Phases 5–7 search, feed, and graph

## Decision

Use Gemini Embedding 2 (`gemini-embedding-2`) at 1536 dimensions. The same `output_dimensionality` value lives in config and is sent on every call, including search queries.

## Rationale

- Reuses the Gemini key already in the stack, keeping the project to two AI providers.
- 1536 stays under pgvector's 2,000-dimension limit for HNSW indexes, halves storage compared with 3072, and matches the original spec.
- Unlike the LLMs in [0002](0002-model-versions.md), changing the embedding model later means re-embedding the whole library, so this choice should be stable.

## Alternatives considered

- OpenAI `text-embedding-3-large` (the original spec's example; adds a third provider)
- Voyage AI (third provider)
- A local open-source model (no cost, but awkward once deployed)
- 3072 dimensions (exceeds the HNSW limit) or 768 dimensions (smaller than needed at personal scale)
