# 0006: Chunking

- **Status:** Accepted
- **Date:** 2026-09-28
- **Affects:** Phase 1 pipeline and schema, Phase 3 neighbor lookup, Phase 5 search and backlinks, Phase 6 feed scoring

## Decision

- Chunk any item longer than one target chunk (a few hundred to about a thousand tokens), splitting at natural structure: headings, paragraphs, PDF pages, and YouTube chapters. Use a size cap with small overlap as the fallback. Short items stay as one chunk.
- Every chunk records its position: character offset, page, or timestamp.
- Each item also gets one summary embedding.
- For long transcripts only, Gemini returns topic sections (a title plus a start marker) in the existing extraction call. Markers point to positions; Gemini does not rewrite text. Added in Phase 5.
- Search groups chunks by item and deep-links to the passage, page, or timestamp.
- Feed relevance (summary embedding, best chunk, or a mix) is tuned in Phase 6.
- Phase 1 is split into three steps: fetch and clean; extract and validate; chunk, embed, and store.

## Rationale

- Chunking started as a workaround for the embedding model's 8,192-token limit, but the real reason is retrieval quality: one embedding for a multi-topic item blurs its topics even when it fits the limit.
- Structure-aware splitting costs nothing extra, and recorded positions enable "they talk about that toward the end" links.
- The summary embedding covers item-level uses (topic centroids, interest profile, finding related items for Sonnet). Chunks cover passage-level uses (search, backlinks).
- Topic detection only adds value where content lacks structure, and folding it into the existing Gemini call keeps the cost small.
- Basic chunking stays in Phase 1 because embeddings depend on it. Adding it later would mean a schema change and re-embedding everything.

## Alternatives considered

- Chunk only items over the model limit
- Fixed-size chunking only
- Topic detection for all content
- Chunking as a separate phase
- No summary embedding
