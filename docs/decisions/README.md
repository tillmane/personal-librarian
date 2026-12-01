# Decision Log

Each file records a choice that would be expensive or confusing to reverse, with the reasoning behind it. Add a new file for each new decision, numbered in sequence. Don't edit an accepted decision to change it; write a new one that supersedes it and update the old one's status.

| # | Decision | Status |
| --- | --- | --- |
| [0001](0001-embedding-model.md) | Gemini Embedding 2 at 1536 dimensions | Accepted |
| [0002](0002-model-versions.md) | Pin exact model IDs in config | Accepted |
| [0003](0003-depth-toggle-and-slider.md) | Depth toggle as slider presets; default 0.75 | Accepted |
| [0004](0004-multi-user-ready-staged-infrastructure.md) | One user first, multi-user ready; staged infrastructure | Accepted |
| [0005](0005-per-user-storage.md) | Per-user storage with a schema that allows sharing later | Accepted |
| [0006](0006-chunking.md) | Structure-aware chunking, positions, summary embedding | Accepted |
| [0007](0007-edge-weights.md) | Store similarity and confidence on every edge | Accepted |
| [0008](0008-graph-storage.md) | Graph stored in Postgres, NetworkX for analysis; conditions for moving to Neo4j | Accepted |
| [0009](0009-backend-runtime.md) | Backend runtime is FastAPI (Python) | Accepted |
| [0010](0010-task-queue.md) | Task queue is Celery with Redis | Accepted |
| [0011](0011-vector-store.md) | Vector store is pgvector | Accepted |
| [0012](0012-auth-provider.md) | Auth provider is Clerk | Accepted |
| [0013](0013-sonnet-via-bedrock.md) | App calls Claude Sonnet through AWS Bedrock | Superseded by 0015 |
| [0014](0014-orm-and-migrations.md) | ORM and migrations are SQLAlchemy 2.0, Alembic, and psycopg 3 | Accepted |
| [0015](0015-sonnet-via-anthropic-api.md) | App calls Claude Sonnet through the Anthropic API | Accepted |
| [0016](0016-fetch-and-clean.md) | Fetching and cleaning happen in code, before Gemini | Accepted |
| [0017](0017-extraction-schema.md) | Extraction schema, fixed taxonomy with suggestions, prompt versioning | Accepted |
