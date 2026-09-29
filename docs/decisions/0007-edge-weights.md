# 0007: Edge weights

- **Status:** Accepted
- **Date:** 2026-09-28
- **Affects:** Phase 3 graph construction and Sonnet prompt, Phase 7 visualizer and detail drawer

## Decision

- Store two scores on every edge: **similarity** (cosine similarity between embeddings) and **confidence** (Sonnet's judgment that the relationship is real, scored against a written rubric).
- A rule in config combines them into the single weight W used by the slider, toggle, and edge styling.
- The detail drawer shows why each connection exists: an explicit relationship type or thematic similarity.
- Neither score gets its own visual treatment on the graph.
- Possible future feature: a "surprising connections" view showing high-confidence, low-similarity edges.

## Rationale

- The two scores answer different questions: "are these about similar things?" and "is this relationship real?"
- Where they disagree is the most valuable signal. High confidence with low similarity marks the non-obvious relationships the graph exists to find. High similarity with no explicit relationship flags overlapping content.
- Storing both raw values lets the combining rule and cutoffs be retuned without rerunning Sonnet.
- Similarity is free to compute, and confidence is already paid for in Phase 3.
- Keeping the graph styling to one dimension avoids visual clutter.

## Still to define before Phase 3

- The combining rule
- The confidence rubric (for example: 1.0 = explicitly defines; 0.8 = discusses at length; 0.5 = mentions in context)
- Cutoff tuning against real content, since similarity scores tend to bunch high and LLM confidence tends toward round, high numbers

## Alternatives considered

- Store similarity only (misses non-obvious relationships)
- Store confidence only (misses thematic overlap)
- Store only the combined W (every retune means reprocessing)
- Show both scores visually on the graph (cluttered)
