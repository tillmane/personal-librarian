# 0008: Graph storage in Postgres, with NetworkX for analysis

- **Status:** Accepted
- **Date:** 2026-09-29
- **Affects:** Phase 0 setup, Phase 3 graph construction, Phase 7 visualizer and clusters, Phase 9 deployment and backups
- **Replaces in the spec:** Neo4j and AuraDB as the graph store

## Decision

- Store the knowledge graph in PostgreSQL as a nodes table and an edges table, alongside content, embeddings, and user data. Each edge row carries source, target, edge type, similarity, confidence, combined W, level, and `user_id` (see [0007](0007-edge-weights.md)).
- Use NetworkX in background jobs for graph analysis, starting with community detection for topic clusters. Results (cluster IDs per node) are written back to Postgres.
- All graph reads and writes go through a single graph module with a small interface (for example: add node, add edge, neighbors, subgraph for a user, compute communities). No graph SQL or recursive queries outside that module.

## Rationale

- One database instead of two: content, graph, and user scoping stay consistent, share transactions, and back up together.
- Fewer services to run in every stage, and no separate graph database bill.
- The graph is small per user (thousands of nodes, not millions), and the queries needed (neighbors, one or two hops, a user's full subgraph for Phase 7) are simple in SQL.
- The graph module keeps a future move to Neo4j contained: the module's internals change, callers don't.

## Conditions for moving to Neo4j

Revisit this decision when **any one** of the following is true **and** reasonable tuning within Postgres (indexes, query rewrites, caching, precomputed results) has not fixed it:

1. **Interactive query latency.** For a single user's graph, neighbor or two-hop lookups exceed 200 ms at p95, or loading the full graph payload for the Phase 7 visualizer exceeds 2 seconds at p95.
2. **Analysis time or memory.** Community detection for one user's graph takes longer than 5 minutes in a background job, or exceeds the worker's memory limit, making it impractical to rerun after ingestion.
3. **Query depth becomes a core feature.** A planned feature depends on traversals deeper than two hops or on variable-length path queries (for example, "show how concept X connects to concept Y across my library") as part of normal interactive use, rather than an occasional background job.
4. **Maintainability.** The graph module needs more than three distinct recursive SQL queries, or a graph query repeatedly breaks or needs rework because it is hard to reason about in SQL.
5. **Cross-user graph features.** A Stage 3 feature requires graph analysis across many users' graphs at once.

**Checkpoint:** re-measure conditions 1 and 2 whenever any single user's graph passes 100,000 edges, even if no one has noticed a problem.

**Not enough on their own:** wanting Cypher's syntax, wanting Neo4j Browser for visual debugging, or the original spec having named Neo4j. Visual debugging can be covered by exporting a user's subgraph to a file for inspection.

The thresholds above are starting points. If real use shows they're wrong, adjust them in a new decision that supersedes this one.

## How the measurements get taken

- Phase 7 includes timing for the graph payload and neighbor lookups.
- Phase 9 observability records graph query latency and community detection run time alongside other metrics.

## Alternatives considered

- Neo4j from the start (the original spec): stronger multi-hop querying, built-in community detection (GDS), and visual tooling, at the cost of a second database to run, sync, secure, and pay for.
- NetworkX alone, rebuilding the graph in memory: no persistence or user scoping of its own, so it still needs a store.
