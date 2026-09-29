# 0005: Per-user storage, built so sharing stays possible

- **Status:** Accepted
- **Date:** 2026-09-28
- **Affects:** Phase 1 schema and pipeline, Phase 5 search, Phase 8 extension, all content queries

## Decision

Store all layers per user for now:

1. Cleaned text (no raw HTML or images)
2. Extracted details
3. Embeddings
4. Graph connections
5. Personal layer (feed scores, "Why It Matters" cards, read and archive status, weight adjustments, tags)

Build three things in from Phase 1 so shared storage remains possible later:

1. A `content` table for layers 1–3, linked to users through `user_items`, which holds layers 4–5.
2. All content access goes through the user's link, never directly by owner.
3. Each item records how it arrived: backend fetch of a public URL, extension, upload, or paste.

Revisit sharing public-URL content if cost tracking shows meaningful repeat processing.

## Rationale

- **Why store text at all:** it's needed for re-processing after model or cutoff changes, keyword search, pages that change or disappear, paywalled captures that can't be re-fetched, and items with no URL (uploads, pastes). Opening the original remains the main way to read an item.
- **Why per-user:** it keeps libraries private, prevents paywalled or uploaded content from crossing accounts, makes deletion real, and is simpler to build.
- **Why the savings from sharing are small:** sharing only avoids the cheap extraction and embedding steps. The Sonnet pass (graph connections, "Why It Matters" cards) runs per user either way.
- **Why build the three pieces now:** they're nearly free in Phase 1, and they turn a later switch into a contained change (a lookup before processing, reference-counted deletion) instead of a migration touching every query.

## Alternatives considered

- Shared storage for layers 1–3 (saves repeat Gemini cost, but risks leaking private or paywalled content and complicates deletion)
- Hybrid sharing of public-URL content only (deferred, not rejected)
- Not storing text and re-fetching by URL
