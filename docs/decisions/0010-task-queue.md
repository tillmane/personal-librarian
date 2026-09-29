# 0010: Task queue is Celery with Redis

- **Status:** Accepted
- **Date:** 2026-09-29
- **Affects:** Phase 0 setup, Phase 2 async jobs, Phase 4 bulk import, Phase 6 score recalculation, Phase 7 community detection

## Decision

Background work runs on Celery workers, with Redis as the broker. Workers publish job progress through Redis, and the FastAPI backend relays it to the browser over WebSockets.

## Rationale

- Follows from 0009: a Python backend needs a Python task queue.
- Celery is mature, well documented, and well known to Claude Code, which lowers the risk of subtle queue bugs.
- Redis is already in the stack for WebSocket state.

## Alternatives considered

- BullMQ (Node library; would require a Node worker handing work to Python)
- arq (lighter and async-native; a reasonable fallback if Celery's setup proves heavier than it's worth)
