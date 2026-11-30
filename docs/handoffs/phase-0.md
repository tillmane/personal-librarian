# Phase 0 handoff

## Built

- `docker compose up --build` starts the full local stack:
  - Postgres 16 with pgvector 0.8.1, plus a separate `librarian_test` database
  - Redis
  - the FastAPI backend, which runs Alembic migrations on start
  - a Celery worker
  - the Next.js 16 frontend
- Clerk sign-in works end to end. FastAPI verifies every session token (JWKS signature, expiry, issuer, `azp`) and creates the app's `users` row on first sign-in. The home page shows the app user ID the backend verified.
- User scoping is in place. Every table except `users` uses `UserOwnedMixin`, queries start from `scoped(Model, user_id)`, and `tests/test_scoping.py` enforces both.
- There are two LLM clients, `GeminiClient` (generate, plus embed at 1536 dims) and `ClaudeClient` (Sonnet). Every call takes an `LlmContext` and is logged to `llm_calls` with user, job, tokens, latency, and status, including failures.
- `scripts/check_llm.py` makes live calls to both providers. It is for manual use only.
- CI runs on every PR and push to main: backend ruff and pytest (against a pgvector service), frontend lint, typecheck, and build. First run passed on PR #1, with 29 tests run and none skipped.

## Differences from the plan

- **Sonnet goes through the Anthropic API, not Bedrock.** The owner's AWS account is blocked from Bedrock model access at the account level ("Access to Bedrock models is not allowed for this account"). The block wasn't resolved after weeks with AWS Support. `boto3`, the AWS settings, and the `~/.aws` mount are removed. See 0015.
- **Both LLM clients have timeouts and retries.** The plan didn't ask for them. An overloaded `gemini-3.8-flash` held one request open for 224 s, so both clients now time out (Gemini 90 s, Claude 120 s) and retry 429 and 5xx errors. The values are in config.
- **Claude requests turn on server-side refusal fallbacks** (`fallbacks: "default"`). A request that is still refused raises `ClaudeRefusalError` rather than returning empty text.

## Decisions made

- [0014](../decisions/0014-orm-and-migrations.md): SQLAlchemy 2.0, Alembic, and psycopg 3, with sync sessions for now.
- [0015](../decisions/0015-sonnet-via-anthropic-api.md): Claude Sonnet through the Anthropic API. Supersedes 0013.

## Open questions

- **Is `gemini-3.8-flash` reliable enough for Phase 1?** On 2026-11-29 it was intermittently returning `503 high demand` and `504 DEADLINE_EXCEEDED`, while `gemini-3.5-flash` answered in under a second. If this continues, decide whether to pin 3.5 temporarily (a config change under 0002) or add a model fallback.
- **Spend limits.** Set monthly limits in the Anthropic Console and on the Gemini API project before Phase 4's bulk import.

## Notes for next phase

- Clerk logs a deprecation warning for `createRouteMatcher` in `frontend/proxy.ts`. It works, but the recommended path is auth checks in each page or layout. Fix it before the next Clerk major version.
- On a fresh checkout, run `npx next typegen` before `npm run typecheck`, or `LayoutProps` won't resolve. CLAUDE.md already notes this.
- Python stdout in `docker compose exec` is buffered. `check_llm.py` now flushes each line, so use the same approach in any new long-running script.
- `docs/reference.md` explains Docker and Clerk for anyone new to the stack.
- Phase 1 needs a schema decision for `content`, `user_items`, chunks, terms, and entities (0005, 0006), plus a small set of real test URLs, PDFs, and YouTube links.
