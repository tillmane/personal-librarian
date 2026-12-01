# 0017: Extraction schema, taxonomy, and prompt versioning

- **Status:** Accepted
- **Date:** 2026-11-30
- **Affects:** Phase 1 Steps 2–3 (extraction and storage), Phase 3 graph, Phase 5 glossary, Phase 6 feed and filters, Phase 7 graph filters

## Decision

- **One Gemini Flash call per document** returns, as JSON constrained by a response schema and then validated with Pydantic (`app/extraction/schema.py`):
  - `title` (max 200 chars) and `summary` (two sentences, max 600 chars)
  - `category`: exactly one value from a **fixed list in config** (`taxonomy_categories`), with `"Other"` last
  - `category_fit`: `strong` or `weak`. When it's `weak`, `suggested_category` must name a short new category; when it's `strong`, it must be null. Suggestions are collected for the owner to review. The list only changes when the owner edits config.
  - `intent`: one of tutorial, opinion_analysis, news, research_report, reference, product_spec, interview_conversation, case_study, profile, other
  - `terms` (max 25): domain concepts, each with a **one-sentence definition as this document uses it**
  - `entities` (max 40): name plus type (person, organization, tool, software_library, location, other)
- **The taxonomy is app-wide config, not per-user data**, so it may appear in Gemini prompts (0005). If users ever get their own taxonomies, per-user categorization moves to the Sonnet layer.
- **Prompt versioning.** Every result stores `model` and `prompt_version` (`extract-v1+cat-<hash of the category list>`). Changing the prompt, the model, or the category list makes older extractions identifiable for re-running.
- **Prompt-injection defense** (spec §6): the document and its source metadata go in `<document-NONCE>` and `<source-NONCE>` blocks with a random nonce per call. Lookalike tags in scraped text are neutralized. The system instruction says block contents are data, never instructions.
- **Validation failures** are retried once, with the validation error sent back to the model. A second failure raises `ExtractionError`. Every attempt is logged to `llm_calls` (0004).
- **Grounding filter.** After validation, terms and entities are de-duplicated, and any whose words don't appear in the document are dropped and counted (`dropped_ungrounded`). Matching ignores case, accents, punctuation, and a plural "s".
- **Long documents.** Above `extraction_max_input_chars` (120,000 by default, about 30k tokens), the prompt gets the first 80% and last 20% of the budget with an explicit omission marker, and the result is flagged `truncated`.

## Rationale

- **Fixed categories** keep feed grouping and graph filters consistent. Free-form names drift ("Energy Systems" vs "Energy"). The weak-fit suggestion shows where the list falls short without letting it grow unreviewed.
- **Definitions now** give the Phase 5 glossary immediate content at almost no extra cost. Grounding them in the document keeps them from being generic.
- **Constrained JSON plus Pydantic:** the response schema makes valid output far more likely, and Pydantic remains the authority before anything is stored.
- **Grounding filter:** extraction models sometimes add plausible terms or entities the text never mentions. Those would pollute the glossary and graph.
- **Versioning:** Step 3 persists these fields. Without the model and prompt version, re-processing after an upgrade (0002) would mean re-running everything blindly.

## Alternatives considered

- Free-form categories (drift), or a fixed list with no suggestions (no signal when it stops fitting)
- Terms without definitions (the glossary would need a separate pass later)
- Multiple specialized calls per document (more cost and latency, little gain at this size)
- Summarizing long documents in pieces (map-reduce): deferred until real content shows truncation hurts
