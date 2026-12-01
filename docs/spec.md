# Personal Librarian Agent: Project Requirements & System Specification

**Revision 2 · September 2026** · Supersedes the original specification (PDF).

Companion to [`plan.md`](plan.md). Decisions referenced below live in [`decisions/`](decisions/). Items still undecided are marked **[Open]** and collected in [Open items](#open-items).

## Revision notes

This revision incorporates planning decisions 0001–0017 and cleans up formatting and typos in the original. Decision 0015 supersedes 0013: Claude Sonnet is now called through the Anthropic API, not AWS Bedrock.

| # | Decision | Where it shows up |
| --- | --- | --- |
| [0001](decisions/0001-embedding-model.md) | Embeddings use Gemini Embedding 2 at 1536 dimensions. | §3, §5, §7, Appendices A–C |
| [0002](decisions/0002-model-versions.md) | Exact model IDs are pinned in config and set to current versions at build time. | §3, §5 |
| [0003](decisions/0003-depth-toggle-and-slider.md) | The depth toggle acts as presets for the weight slider; slider default is 0.75. | Feature 6 |
| [0004](decisions/0004-multi-user-ready-staged-infrastructure.md) | Built for one user first but multi-user ready; infrastructure grows in three trigger-based stages. | §1, §3, §6, §7 |
| [0005](decisions/0005-per-user-storage.md) | All data is stored per user, with the schema built so public content can be shared later. | §3, Features 1–2, §6, Appendices A–C |
| [0006](decisions/0006-chunking.md) | Structure-aware chunking, recorded chunk positions, one summary embedding per item, and topic sections for long transcripts. | §3, Features 3–5, Appendices A–C |
| [0007](decisions/0007-edge-weights.md) | Every edge stores both similarity and confidence, combined into W by a config rule. | Features 4 and 6, Appendices A–C |
| [0008](decisions/0008-graph-storage.md) | The graph is stored in Postgres, with NetworkX for analysis; specific conditions trigger a move to Neo4j. | §3, §5, §7, Appendices A and C |
| [0009](decisions/0009-backend-runtime.md) | The backend is FastAPI (Python). | §5 |
| [0010](decisions/0010-task-queue.md) | Background jobs run on Celery with Redis. | §5, §7 |
| [0011](decisions/0011-vector-store.md) | Embeddings are stored in pgvector. | §5, §7 |
| [0012](decisions/0012-auth-provider.md) | Sign-in uses Clerk. | §5, §6, §7 |
| [0013](decisions/0013-sonnet-via-bedrock.md) | Superseded by 0015. (The app called Claude Sonnet through AWS Bedrock.) | — |
| [0014](decisions/0014-orm-and-migrations.md) | The ORM and migrations are SQLAlchemy 2.0, Alembic, and psycopg 3. | §5 |
| [0015](decisions/0015-sonnet-via-anthropic-api.md) | The app calls Claude Sonnet through the Anthropic API. | §3, §5, §6, §7 |
| [0016](decisions/0016-fetch-and-clean.md) | Fetching and cleaning happen in code before Gemini; Gemini sees only cleaned text. | Feature 1, Appendix C |
| [0017](decisions/0017-extraction-schema.md) | Extraction schema: fixed category list with weak-fit suggestions, terms with definitions, prompt versioning. | Appendices A–B |

## 1. Project Description

The Personal Librarian Agent is a compound AI personal knowledge management (PKM) application designed to automate the ingestion, organization, mapping, and ranking of unstructured media (articles, YouTube videos, PDFs, and term definitions). Beyond standard semantic vector search, the Librarian Agent constructs an associative knowledge graph to document non-obvious relationships between concepts and stack-ranks content based on personal interest vectors and career relevance goals.

The system is built for a single user first. Every record is scoped to a user from the start, so the application can open to additional users later without restructuring its data.

## 2. Objective

- Transform fragmented personal reading lists, bookmarks, and chat transcripts into a structured, queryable knowledge base.
- Automatically identify and extract key entities, definitions, and relationships between disparate pieces of content.
- Provide an intelligent stack-ranked feed that prioritizes content aligned with career development goals and active areas of interest.
- Support seamless single-item ingestion and bulk import workflows (e.g., browser bookmark exports) with asynchronous background processing.

## 3. High-Level Requirements

- **Multi-Modal Ingestion:** Ingest web pages, YouTube transcripts, uploaded PDFs, pasted text and transcripts, and multi-line URL lists or bookmark files.
- **Compound AI Architecture:** Use three model roles, each with an exact model ID pinned in configuration and upgraded deliberately rather than through "latest" aliases:
  - A high-capacity, low-latency LLM (Gemini Flash family) for heavy-lift extraction, structured JSON parsing, and topic sections for long transcripts.
  - A high-reasoning LLM (Claude Sonnet family, called through the Anthropic API) for deep synthesis, graph mapping, relationship confidence scoring, and relevance scoring.
  - An embedding model (Gemini Embedding 2, 1536 dimensions) for chunk-level and item-level semantic similarity.
- **Hybrid Persistence:** Combine relational storage of each item's cleaned text and extracted details, vector embeddings (one per chunk plus one summary embedding per item), and an entity-relationship knowledge graph whose edges store both semantic similarity and relationship confidence. All three live in a single PostgreSQL database; the graph is stored as nodes and edges tables and analyzed with NetworkX.
- **Multi-User Readiness:** Hosted sign-in from day one, a user identifier on every record, all content access routed through the user's link to that content, and every LLM call tagged by user for cost tracking.
- **Asynchronous Job Management:** Offload heavy ingestion tasks to a background job queue with real-time UI progress updates via WebSockets.
- **Interactive UI:** Deliver a clean front-end experience encompassing an intake bar, a stack-ranked feed, an interactive knowledge graph visualizer, and a personal term dictionary.

## 4. Feature List, Detailed Requirements & Assumptions

### Feature 1: Intake Surface & Quick Definition

**Requirements**

- Single-input search bar accepting plain text, web links (HTTP/HTTPS), YouTube links, or structured prompts (e.g., `Define: [Term]`).
  - Button label: **Catalog**
  - Input placeholder: "Paste a URL, drop a transcript, or enter a definition to catalog..."
  - Button states during asynchronous processing: Idle `[ Catalog ]` → Processing `[ Cataloging... ]` → Complete `[ Cataloged ]`
- Instant response acknowledging ingestion and returning an async job token.
- Automatic title, favicon, and source metadata extraction.
- Each item records how it arrived: backend fetch of a public URL, browser extension capture, file upload, or paste.
- The cleaned text of each item is stored (no raw HTML or images) for re-processing, keyword search, and resilience to changed or deleted pages. Opening the original source remains the primary way to read an item; the stored copy is a fallback when the original is paywalled or gone.

**Assumptions**

Web scraping uses standard HTTP clients, with a headless-browser fallback for pages that render their content with client-side JavaScript.

**Paywall handling**

A browser extension extracts content directly within the active browser tab, using the authenticated session and rendered page to capture paywalled text visible on screen. This avoids backend scraping barriers, anti-bot detection, and IP blocks without requiring a credential vault. Content captured through the extension is private to the user who captured it and is never shared with or detectable by other accounts.

### Feature 2: Bulk Bookmark Import & Staging Zone

**Requirements**

- Accept Netscape HTML bookmark files and CSV link lists.
- Display a pre-import staging table with columns for URL, Title, Inferred Category (from bookmark folder structure), and Duplicate Status.
- Duplicate Status is based on the canonical URL at staging time. After fetching, a SHA-256 hash of the cleaned text catches duplicates that arrive under different URLs.
- Allow multi-select filtering, batch tagging, and duplicate handling (Skip vs. Overwrite).
- Provide a batch execution dashboard showing real-time job progress (Queued, Fetching, Extracting, Complete, Failed), with a retry option for failed items.
- **Paywall handling [Open, proposed]:** Bulk import fetches from the backend only, so paywalled pages cannot be captured. They are flagged as paywalled in the dashboard so they can be cataloged individually through the browser extension.

**Assumptions**

Bulk processing is rate-limited at the application layer to avoid exceeding external API limits. Large batches process asynchronously through background task queues.

### Feature 3: Dynamic Stack-Ranked Feed

**Purpose**

Provide a personalized, continuously updated content feed that ranks cataloged items, transcripts, and web sources based on contextual relevance, recency, and alignment with active focus areas rather than simple reverse-chronological order.

**Anchor baselines and sorting logic**

The feed's Relevance Vector Score is calculated relative to a selectable anchor baseline (UI control):

- **Dynamic Interest Profile (default):** A rolling, weighted composite vector generated from recent cataloging activity, glossary views, and reading history.
- **Preset Topic Selector:** The centroid of the summary embeddings of all items in a top-level taxonomy category (e.g., Energy Systems, Software Architecture).
- **Free-Text Focus Anchor:** An ad-hoc query vector generated from an open-text focus prompt (e.g., "Demand response API integrations for regional utilities").

**Ranking formula**

```
Final Score = (Relevance Vector Score × 0.6) + (Recency Score × 0.2) + (Interest Alignment × 0.2)
```

- **Relevance Vector Score (0.6):** Cosine similarity between the item and the selected anchor vector. Whether the item is represented by its summary embedding, its best-matching chunk, or a blend of the two is set in configuration and tuned against real content in Phase 6 **[Open]**.
- **Recency Score (0.2):** Time-decay metric calculated from the item's ingestion timestamp.
- **Interest Alignment (0.2):** Direct match score against user-configured high-priority learning goals and career focus parameters, evaluated by the reasoning engine.

**UI components**

- **"Why It Matters" summary card:** An inline AI-generated snippet explaining why the item was prioritized, referencing how its content intersects with the user's active goals or selected anchor.
- **Direct action buttons** on each item card:
  - `[ Mark as Read ]`: Removes the item from the active feed view.
  - `[ Adjust Weight ]`: Manually boosts or dampens the item's relevance score to fine-tune future calculations.
  - `[ Archive ]`: Moves the item out of the active feed while keeping it indexed in search and the knowledge graph.

**Assumptions**

- Users periodically update their profile (career focus, learning goals) or use the free-text focus anchor to keep rankings aligned with evolving priorities.
- The system recalculates feed scores asynchronously whenever the active topic anchor or profile parameters change.

### Feature 4: Interactive Knowledge Graph Visualizer

**Requirements**

- Render an interactive 2D force-directed graph connecting Content Nodes, Entity Nodes, and Term Nodes. Content nodes represent whole items, never individual chunks.
- Clicking a node highlights its immediate neighbors and slides out a detail drawer with summaries and connected links. The drawer explains why each connection exists: an explicit relationship type identified by the reasoning engine (e.g., DEFINES, CONTRADICTS) or thematic similarity.
- Filter nodes by dynamic, unsupervised topic clusters.
- *Possible future feature:* a "surprising connections" view showing edges with high relationship confidence but low semantic similarity, which mark the non-obvious relationships the graph exists to find.

**Assumptions**

Graph size is capped or paginated in the viewport to maintain 60 fps rendering using canvas or WebGL.

### Feature 5: Glossary & Hybrid Search

**Requirements**

- Dedicated search combining full-text keyword search, exact term lookup, and vector semantic search at the chunk level, with merged ranking.
- Results are grouped by item, so an item with several matching chunks appears once.
- Each result links to where the match occurs: the passage on the original web page, the PDF page, or the video timestamp.
- Long transcripts show topic-section titles (e.g., "Grid-scale batteries — 1:42:10") as labels on results and backlinks.
- Slide-out "Term Drawer" displaying definitions, synonyms, related concepts, and backlinks to every article or transcript mentioning the term, pointing to the relevant passage where possible.

**Assumptions**

Terms are extracted during the initial heavy-lift pass and cross-referenced against an internal dictionary database.

### Feature 6: Interactive Graph Filters (Depth Toggle & Weight Threshold Slider)

Provide real-time interactive controls on the knowledge graph canvas to manage visual noise, allowing users to move between tight, primary conceptual relationships (Level 1) and broad, contextual associations (Level 2) without reloading graph data.

**Edge weight (W)**

Every edge stores two scores: **similarity** (cosine similarity between embeddings) and **confidence** (the reasoning engine's judgment that the relationship is real, scored against a written rubric). A rule in configuration combines them into a single weight, W, which drives the controls and styling below. Because both raw scores are stored, the combining rule and the cutoffs can be retuned without re-running the reasoning engine. The combining rule and the confidence rubric are defined before Phase 3, and cutoffs are tuned against real content **[Open]**.

**UI controls**

- **Relationship Depth Toggle (segmented control)**
  - Options: `[ Level 1: Direct ]` | `[ Level 1 + 2: Broad ]` | `[ Custom ]`
  - Default: Level 1: Direct, for a crisp, uncluttered initial load.
  - The toggle acts as a set of presets for the slider: Level 1: Direct sets the slider to 0.75, and Level 1 + 2: Broad sets it to 0.40. Dragging the slider to any other value switches the toggle to Custom.
- **Semantic Weight Threshold Slider**
  - Range: 0.00 to 1.00, step 0.05. Default: 0.75.
  - Shows or hides edges based on W. Nodes left with no visible edges fade to 20% opacity or auto-hide, based on a user setting.

**Visual cues and node styling**

Edge styling follows the fixed Level 1 / Level 2 boundaries, regardless of where the slider is set. The slider controls only which edges are visible.

| Connection level | Edge weight (W) | Line style | Color / opacity | Spring force (layout physics) |
| --- | --- | --- | --- | --- |
| Level 1 (Strong) | W ≥ 0.75 | Solid, 2.5px | Accent color (100% opacity) | High tension (pulls nodes close) |
| Level 2 (Weak) | 0.40 ≤ W < 0.75 | Dashed, 1.0px | Muted grey, translucent (40% opacity) | Low tension (allows floating) |
| Filtered out | W < 0.40, or below the slider | Hidden | Hidden | No force applied |

**Technical implementation and performance**

- **Front-end state management:** The full graph payload (nodes and edges with precomputed scores) is loaded into front-end state once. Filtering runs client-side using JavaScript or Web Workers to keep layout recalculation at 60 fps during slider adjustments.
- **Physics engine response:** Adjusting the slider or toggle updates force parameters in the force-directed layout engine (e.g., D3-force), triggering a smooth re-stabilization animation.

## 5. Tech Stack

| Layer | Technology | Purpose | Selection rationale |
| --- | --- | --- | --- |
| Front end | Next.js 16 (app router), Tailwind CSS, shadcn/ui | Web application framework and component UI. | Server-side rendering for fast initial loads, API routing, and accessible components for complex dashboards. |
| Graph visualization | react-force-graph / D3.js | Interactive canvas-based knowledge graph rendering. | High-performance 2D rendering that holds 60 fps during dynamic force simulation updates. |
| Backend runtime | Python 3.11+ with FastAPI | API orchestration, scraping pipelines, LLM middleware, and WebSocket progress updates. | The pipeline is Python-heavy (PDF parsing, transcripts, NetworkX, Pydantic). FastAPI is async-native and supports WebSockets. Next.js is the front end only. |
| Queue and async workers | Celery with Redis as broker | Background task execution for ingestion, bulk import, score recalculation, and graph analysis. | A Python backend needs a Python queue. Celery is mature and well documented; Redis is already in the stack. |
| Heavy-lift AI engine | Gemini Flash family; exact model ID pinned in config (current as of Sept 2026: `gemini-3.8-flash`) | Extraction, HTML parsing, transcript ingestion, structured JSON, topic sections. | Very large context window, low latency, and low cost per call; well suited to raw pages and structured output. |
| Reasoning AI engine | Claude Sonnet family through the Anthropic API; exact model ID pinned in config (current as of Nov 2026: `claude-sonnet-5-5`) | Synthesis, relationship confidence and graph edges, relevance scoring. | Strong reasoning for nuanced relationship identification, confidence scoring, and contextual relevance. The direct API keeps Claude billing with the owner's existing Anthropic account and gets new features on release. |
| Embedding model | Gemini Embedding 2 (`gemini-embedding-2`) at 1536 dimensions | Chunk and summary embeddings for search, feed, and graph similarity. | Reuses the Gemini key. 1536 dimensions fit pgvector's HNSW index limit. The same output dimensionality is sent on every call. |
| Database (relational, vector, and graph) | PostgreSQL 16+ with pgvector 0.8.0+; graph stored as nodes and edges tables | Content, user data, embeddings with HNSW similarity search, and the knowledge graph. | One database keeps content, vectors, graph, and user scoping consistent, with no sync between stores. Graph access goes through a single module so a move to Neo4j stays contained if the conditions in decision 0008 are met. |
| Graph analysis | NetworkX, run in background workers | Community detection for topic clusters. | Sufficient at personal scale; results are written back to Postgres. |
| Authentication | Clerk | Sign-in for the web app and the browser extension; token verification in FastAPI. | Smooth Next.js integration, standard tokens for the Python backend, extension support, and invite-only sign-up for Stage 2. |

## 6. Security Considerations

- **API key isolation:** The Gemini API key, the Anthropic API key, Clerk secrets, and database credentials reside in server-side environment variables and are never exposed to the client bundle or extension build.
- **Per-user data isolation:** Every record carries a user identifier, and all content reads go through the user's link to that content. Content captured through the extension, uploaded, or pasted is never visible to or detectable by another account. Deleting an item removes the user's copy.
- **Content sanitization and XSS prevention:** Scraped HTML and markdown summaries are sanitized (e.g., with DOMPurify) before rendering in the React DOM.
- **Data encryption:** All data in transit uses TLS 1.3. User profile vectors, saved content, and database backups are encrypted at rest (AES-256).
- **Rate limiting and abuse prevention:** Scraping utilities use request throttling, custom user-agent strings, and timeout bounds to avoid IP blocks or denial-of-service conditions on target servers. Per-user quotas apply once other users are admitted (Stage 2).
- **Input validation and prompt injection defense:** Text ingested from third-party websites or PDFs may contain prompt injection attempts. Ingestion prompts enforce strict system-level delimiters, and all LLM output is validated against structured schemas (e.g., Pydantic) before it is written anywhere.

## 7. Environment Requirements & Infrastructure Setup

### 7.1 Staged environment plan

Infrastructure grows in three stages. Each stage begins when its trigger occurs, not on a fixed date. Because every service runs in containers from the start, moving between stages is mainly a configuration change.

| | Stage 1: Proof of concept | Stage 2: Trusted testers | Stage 3: Open availability |
| --- | --- | --- | --- |
| Trigger | Start of build | Someone other than the owner wants to use it | Sign-ups not personally approved, or load outgrows Stage 2 |
| Users | Owner only | Invited users (invite-only sign-up) | Open sign-up |
| Hosting | Local Docker Compose for development, plus one small hosted environment for daily use | Adds a staging environment (e.g., Vercel Preview or a small cloud server) | Managed cloud production (e.g., AWS ECS or Vercel Production) with full promotion pipeline |
| Databases | Local PostgreSQL container (pgvector and graph tables); a small managed Postgres instance for the hosted environment | Staging database with anonymized sample data | Dedicated production PostgreSQL with high availability |
| Task queue | Local Redis container with a single Celery worker | Managed Redis with a single Celery worker | Managed Redis with an auto-scaling Celery worker pool |
| LLM usage | Mocked responses for unit tests; live APIs with spend caps | Live APIs with capped rate limits and per-user quotas | Production rate limits with fallback routing |
| Safeguards | Hosted sign-in, per-user scoping, per-user cost tagging | Adds error monitoring and tested backups | Adds the full staging-to-production promotion pipeline |

### 7.2 Runtime and core tooling requirements

- **Application and backend runtime:**
  - Python 3.11+ (virtual environment managed with uv or poetry for reproducible lockfiles).
  - Node.js v20.x LTS or v22.x LTS (required for the Next.js app router and browser extension builds).
- **Database engines and extensions:**
  - PostgreSQL 16.0+ with the pgvector extension (v0.8.0+, for iterative index scans on user-filtered queries) for 1536-dimensional vector similarity with HNSW indexes. The same database holds the graph's nodes and edges tables.
  - NetworkX in background workers for graph analysis, starting with community detection.
  - Redis 7.x+ as the Celery broker and for WebSocket progress updates.
- **Browser extension development:**
  - Chrome Extension API (Manifest V3).
  - Local HTTPS (e.g., mkcert) during development for secure cross-origin communication between the extension and local API endpoints.

### 7.3 CI/CD pipeline and operational safeguards

```
[ Feature Branch ] ─► [ PR Build & Lint ] ─► [ Automated Tests ] ─► [ Staging* ] ─► [ Production ]
                                     │
                (Pytest + Playwright + JSON Schema Validation)

* Staging is added in Stage 2. In Stage 1, tested builds deploy directly
  to the single hosted environment.
```

- **Automated testing:**
  - Unit and schema tests: pytest suites verifying that LLM outputs conform to system JSON schemas before anything is written to the database. These are rerun before any model upgrade.
  - End-to-end scraping tests: Playwright scripts verifying headless-browser fallbacks and readability parsing against static test pages.
- **Configuration and secrets management:**
  - Environment variables (`GEMINI_API_KEY` for extraction and embeddings, `ANTHROPIC_API_KEY` for Claude Sonnet, `DATABASE_URL`, `REDIS_URL`, and Clerk keys) are injected at runtime through a secret manager (e.g., AWS Secrets Manager, Vercel environment variables, or `.env.local` for development).
  - API keys live in `.env.local` in development and in a secret manager when hosted; never in files in the repo. Set a monthly spend limit on the Anthropic and Gemini accounts.
  - Model IDs and embedding dimensionality live in configuration, not code.
  - No credentials in front-end bundles or extension builds.
- **Monitoring and observability:**
  - LLM observability (e.g., LangSmith or Helicone) tracking token usage, cost per ingestion job and per user, API latency, and extraction drift across the heavy-lift and reasoning engines.
  - Application performance monitoring (e.g., Sentry or Datadog) for background queue failures and database query latency, including graph query latency and community detection run time (decision 0008).

## Appendix A: Metadata Types

When content is ingested through the Catalog action, the system records metadata across three layers to power filtering, search, and graph traversal.

### 1. Structural and file metadata (system level)

- **Source URI / origin:** Web URL, file path, or import source (e.g., Chrome HTML bookmark export).
- **Arrival method:** Backend fetch of a public URL, browser extension capture, file upload, or paste.
- **Ingestion timestamp:** Exact date and time the item entered the system.
- **Content fingerprint:** SHA-256 hash of the cleaned text, used together with the canonical URL to prevent duplicate entries.
- **Document format:** Content type (webpage, pdf, chat_transcript, markdown, audio_transcript).
- **Word count and token length:** Size metrics used for chunking.
- **Chunk positions:** The start of each chunk, as a character offset, PDF page, or transcript timestamp.

### 2. Semantic and entity metadata (heavy-lift extraction)

Extracted by the heavy-lift engine during the initial parsing pass. Extraction prompts contain nothing user-specific, so these outputs describe the content itself.

- **Title and canonical summary:** A synthesized two-sentence summary.
- **Extracted domain terms:** Core technical or domain-specific concepts for the glossary, each with a one-sentence definition as the document uses it.
- **Named entities:** People, organizations, tools, software libraries, and locations.
- **Primary topic / taxonomy category:** One category from a fixed list kept in config (e.g., Energy & Grid, Economics, Public Policy & Government), with a fit rating. When the fit is weak, the engine also suggests a new category for the owner to consider adding.
- **Extraction provenance:** The model ID and prompt version used, so items can be re-extracted after a model, prompt, or category-list change.
- **Content intent:** Purpose of the text (e.g., Technical Tutorial, Opinion/Analysis, Product Spec, Reference Guide).
- **Topic sections (long transcripts only):** A short title and start marker for each section, pointing to positions in the text rather than rewriting it.

### 3. Graph and relational metadata (knowledge network level)

Calculated by the reasoning engine and the graph module during relationship construction.

- **Target nodes:** Identifiers for other items or glossary concepts connected to this item.
- **Edge types (predicates):** Explicit relationship labels (e.g., DEFINES, REFERENCES, DEPENDS_ON, CONTRADICTS, EXPLAINS).
- **Edge scores:** Similarity (0.00–1.00, from embeddings), confidence (0.00–1.00, from the reasoning engine's rubric), and the combined weight W with its resulting level (Level 1: Direct or Level 2: Contextual).
- **Embedding model metadata:** Model version (`gemini-embedding-2`) and vector dimension count (1536).

## Appendix B: Example Ingestion Schema (JSON)

Content (the item's text, extracted details, and embeddings) and the user's link to it (graph connections and personal state) are stored separately. Today every link points to that user's own private copy; the split allows public content to be shared later without changing queries. Scores below are illustrative.

```json
{
  "content": {
    "content_id": "cnt_9841a",
    "arrival_method": "public_fetch",
    "metadata": {
      "source_url": "https://example.com/grid-decarbonization",
      "ingested_at": "2026-09-17T22:05:16Z",
      "document_type": "webpage",
      "word_count": 1420,
      "hash_sha256": "bd982d2a575a33b1e8a34a3346ce2c98e5c3e802a57318c1a06b1bd3226f55bf"
    },
    "semantic_properties": {
      "title": "Scaling Virtual Power Plants in Modern Grids",
      "summary": "An analysis of demand response protocols and battery aggregation strategies for grid stabilization.",
      "taxonomy_category": "Energy & Grid",
      "category_fit": "strong",
      "suggested_category": null,
      "intent": "opinion_analysis",
      "glossary_terms_extracted": [
        { "term": "Virtual Power Plant", "definition": "A software-coordinated pool of distributed energy resources dispatched as one plant." },
        { "term": "Demand Response", "definition": "Shifting flexible electricity use to help balance the grid." }
      ],
      "entities": [{ "name": "ERCOT", "type": "organization" }],
      "extraction": { "model": "gemini-3.5-flash", "prompt_version": "extract-v1+cat-1a2b3c4d" }
    },
    "embeddings": {
      "model": "gemini-embedding-2",
      "dimensions": 1536,
      "summary_embedding": "<1536 floats>",
      "chunks": [
        { "chunk_id": "chk_01", "start": { "char_offset": 0 },    "embedding": "<1536 floats>" },
        { "chunk_id": "chk_02", "start": { "char_offset": 4210 }, "embedding": "<1536 floats>" }
      ]
    }
  },
  "user_item": {
    "user_item_id": "ui_33c2",
    "user_id": "usr_001",
    "content_id": "cnt_9841a",
    "status": "active",
    "graph_relationships": [
      {
        "target_node": "concept_vpp",
        "edge_type": "EXPLAINS",
        "similarity": 0.71,
        "confidence": 0.90,
        "weight": 0.88,
        "level": 1
      },
      {
        "target_node": "ui_1022f",
        "edge_type": "REFERENCES",
        "similarity": 0.48,
        "confidence": 0.55,
        "weight": 0.52,
        "level": 2
      }
    ]
  }
}
```

## Appendix C: Hybrid AI Engine Architecture

The architecture splits work across a heavy-lift engine (Gemini Flash), an embedding model (Gemini Embedding 2), and a reasoning engine (Claude Sonnet, through the Anthropic API) to balance cost, speed, and depth. The heavy-lift engine turns raw content into structured data; the embedding model measures semantic closeness; the reasoning engine judges nuanced relationships and meaning.

### Core functional split

| Dimension | Heavy-lift engine (Gemini Flash) | Reasoning engine (Claude Sonnet) |
| --- | --- | --- |
| Primary role | Structural ingestion and mechanical extraction | Synthesis, graph building, and relevance scoring |
| Input type | Unstructured, high-token payloads (raw pages, long transcripts, PDFs) | Structured JSON, extracted text chunks, nearest-neighbor items, and user context |
| Cognitive load | Low to medium (pattern matching, keyword recognition, parsing) | High (nuanced interpretation, multi-hop reasoning, confidence scoring) |
| Optimization focus | Processing speed, large context windows, low cost per token | Precision, logical rigor, semantic accuracy |
| User context | None; outputs describe the content only | Uses the user's goals, profile, and existing library |

### 1. Heavy-lift engine tasks (Gemini Flash)

- **Raw metadata extraction:** Title, canonical summary, document format, and related attributes.
- **Explicit entity and term spotting:** Initial named entity recognition and candidate glossary terms.
- **Topic sections:** For long transcripts, a title and start marker for each section, returned in the same call.
- **JSON schema formatting:** Converting loose text into predictable, validated JSON payloads.

### 2. Embedding model tasks (Gemini Embedding 2)

- **Chunk and summary embeddings:** One embedding per chunk and one per item summary, always at 1536 dimensions.
- **Nearest-neighbor lookup:** Finding the existing items most similar to a new item, so the reasoning engine compares against a focused set rather than the whole library.
- **Similarity scores:** Supplying the similarity value stored on each graph edge.

### 3. Reasoning engine tasks (Claude Sonnet)

- **Graph relationship creation:** Deciding how new content connects to existing nodes, assigning edge types (e.g., DEFINES, REFERENCES, CONTRADICTS) and a confidence score against a written rubric.
- **Level classification:** Confidence and similarity are combined into W by the configuration rule, which places each edge at Level 1 (W ≥ 0.75) or Level 2 (0.40 ≤ W < 0.75).
- **Contextual relevance scoring:** Calculating the Interest Alignment score (0.2 weight) by evaluating how well an item matches the user's goals.
- **"Why It Matters" cards:** Generating personalized snippets explaining why an item was prioritized in the feed.

### How they work together in an ingestion job

```
[ Raw Web Article / Transcript / PDF ]
                  │
                  ▼
┌──────────────────────────────────────────────────────────┐
│ FETCH AND CLEAN (code, no LLM; decision 0016)            │
│ • Fetches safely; headless browser for JS-only pages     │
│ • Strips boilerplate; keeps headings, pages, timestamps  │
│ • Fingerprints the cleaned text                          │
└──────────────────────────────────────────────────────────┘
                  │
          Cleaned text + structural segments
                  │
                  ▼
┌──────────────────────────────────────────────────────────┐
│ HEAVY-LIFT ENGINE (Gemini Flash)                         │
│ • Generates a two-sentence summary                       │
│ • Extracts raw terms: ["VPP", "Grid Stability"]          │
│ • Marks topic sections (long transcripts only)           │
└──────────────────────────────────────────────────────────┘
                  │
          Validated JSON payload + chunked text
                  │
                  ▼
┌──────────────────────────────────────────────────────────┐
│ EMBEDDING MODEL (Gemini Embedding 2, 1536 dimensions)    │
│ • Embeds each chunk and the summary                      │
│ • Finds the nearest existing items                       │
│ • Supplies similarity scores                             │
└──────────────────────────────────────────────────────────┘
                  │
          Nearest neighbors + similarity scores
                  │
                  ▼
┌──────────────────────────────────────────────────────────┐
│ REASONING ENGINE (Claude Sonnet via Anthropic API)       │
│ • Compares "VPP" against existing graph nodes            │
│ • Creates edge: (Doc_A)-[:EXPLAINS]->(VPP)               │
│     similarity 0.71 · confidence 0.90 · W 0.88           │
│ • Evaluates feed alignment with career goals             │
│ • Drafts the "Why It Matters" card                       │
└──────────────────────────────────────────────────────────┘
```

## Open items

These are undecided as of this revision and are tracked in [`plan.md`](plan.md).

| Item | Needed before |
| --- | --- |
| Combining rule for W and the confidence rubric; cutoff tuning against real content | Phase 3 |
| Bulk import paywall handling (proposed: flag paywalled bookmarks for extension capture) | Phase 4 |
| Feed relevance: summary embedding, best chunk, or a blend; recency decay rate; how Adjust Weight feeds back | Phase 6 |
