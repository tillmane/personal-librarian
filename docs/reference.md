# Reference: tools and terms

Short explainers for the tools and terms the project depends on, in alphabetical order. Each one covers what it is, what it does here, and why the project needs it. For the reasoning behind each choice, follow the linked decision records.

## Celery

**What it is.** Celery is a Python library for running *background jobs*: work that is handed off to a separate process instead of being done while a web request waits. The web app puts a job message on a queue (here, Redis, the *broker*), and one or more *workers* pick jobs off the queue and run them.

**What it does here.**

- `backend/app/worker.py` defines the Celery app (`celery_app`), connected to Redis through `REDIS_URL`. Results are also stored in Redis.
- The `worker` service in Docker Compose runs `celery -A app.worker worker`, using the same code and image as the backend.
- Right now there is one smoke-test task, `librarian.ping`. Later phases add the real jobs: fetching URLs and transcripts, Gemini extraction, embeddings, Sonnet relevance scoring, and NetworkX graph analysis.
- Every task takes `user_id` and `job_id` arguments, so every query it runs is filtered by user and every LLM call is tagged for cost tracking (decision 0004).
- Job progress will be pushed to the browser over FastAPI WebSockets.

**Why the project needs it.**

- **Ingestion is slow.** Fetching a page, extracting terms and entities, embedding chunks, and updating the graph can take seconds to minutes. A web request can't wait that long, so the API queues the job and returns right away.
- **Retries and crash safety.** The worker is configured with `task_acks_late=True`, so a job is only marked done after it finishes. If a worker crashes mid-job, the job goes back on the queue.
- **Room to scale.** More workers can be added later without changing the API.

**Things to know.**

- Task arguments must be JSON (plain strings, numbers, lists, dicts). Pass IDs as strings, not ORM objects.
- Tests don't need a running worker. They call task functions directly with LLM calls mocked.
- After changing task code, restart the `worker` container. It doesn't hot-reload like the backend.

Related decisions: [0010](decisions/0010-task-queue.md) (Celery and Redis), [0004](decisions/0004-multi-user-ready-staged-infrastructure.md) (`user_id` and job tags on every job).

## Clerk

**What it is.** Clerk is a hosted sign-in service. It provides the sign-in and sign-up screens, stores accounts and passwords (or connects Google and other providers), manages sessions, and issues signed *session tokens*. Session tokens are short-lived JWTs that prove who the user is.

**What it does here.**

1. **Front end (Next.js).** Clerk's components render the `/sign-in` page. `frontend/proxy.ts` runs Clerk's middleware on every request and sends signed-out visitors to sign-in.
2. **Calling the backend.** When the front end calls FastAPI (`frontend/lib/api.ts`), it attaches the user's Clerk session token as `Authorization: Bearer <token>`.
3. **Backend (FastAPI).** `backend/app/auth.py` verifies every token on every request. It checks the signature against Clerk's public keys (JWKS), the expiry, the issuer (`CLERK_ISSUER`), and the allowed origin (`azp`). It then maps the Clerk user ID to the app's own `users` row, creating that row on your first sign-in. That row's ID is the `user_id` stored on every record and used to filter every query.

**Why the project needs it.**

- **Writing secure sign-in yourself is risky and slow.** Password storage, account recovery, social login, session expiry, and token signing are easy to get subtly wrong. Clerk handles all of that.
- **Multi-user readiness.** The app is built for one user now but designed to open up later. Because every record has a `user_id` that comes from a verified sign-in, adding users later needs no data changes. Clerk also supports invite-only sign-up for that stage.
- **One identity across clients.** The web app now and the Chrome extension in Phase 8 sign in the same way, and the backend verifies both with the same code.
- **The backend can't be bypassed.** The backend doesn't trust the front end's say-so. It checks each token's cryptographic signature itself, so a request without a valid token gets a 401 whatever the browser claims.

**Things to know.**

- **Keys.** These go in `.env.local`:
  - `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` (`pk_...`) is meant to be public and ships to the browser.
  - `CLERK_SECRET_KEY` (`sk_...`) is server-side only. Never prefix it with `NEXT_PUBLIC_`.
  - `CLERK_ISSUER` is your instance's Frontend API URL. The backend uses it to find the public keys.
- **Dashboard.** You manage users, sign-in methods, and keys at https://dashboard.clerk.com.
- **Version note.** This project uses Clerk Core 3. Write `<Show when="signed-in">` instead of the older `<SignedIn>` component.

Related decisions: [0012](decisions/0012-auth-provider.md) (Clerk), [0004](decisions/0004-multi-user-ready-staged-infrastructure.md) (a `user_id` on every record).

## Docker and Docker Compose

**What it is.** Docker runs software in *containers*. A container is an isolated, packaged environment that holds a program plus everything the program needs, such as the right Python or Node version, system libraries, and a database server. Docker Compose starts several containers together from one file (`docker-compose.yml`) and connects them on a private network.

**What it does here.** One command, `docker compose up --build`, starts the whole local stack:

| Service | What runs in it | Port |
| --- | --- | --- |
| `db` | PostgreSQL 16 with the pgvector extension. It holds content, users, embeddings, and the knowledge graph. | 5432 |
| `redis` | Redis, the message broker that hands background jobs to the worker. | 6379 |
| `backend` | The FastAPI app. It runs database migrations on startup, then serves the API. | 8000 |
| `worker` | A Celery worker that runs slow jobs off the request path, such as fetching, LLM extraction, and graph analysis. It uses the same code as `backend`, built from the Dockerfile's `worker` target, which adds headless Chromium (see [Playwright](#playwright)). | none |
| `frontend` | The Next.js dev server. | 3000 |

**Why the project needs it.**

- **One-command setup.** Without Docker, you'd have to install and configure Postgres, pgvector, Redis, Python, and Node on your machine yourself, and keep their versions in sync with production. The containers pin those versions (for example, `pgvector/pgvector:0.8.1-pg16`).
- **The pieces have to run together.** The app is five cooperating processes, not one program. Compose starts them in the right order, using health checks so the backend waits for the database, and gives each one the right connection settings.
- **The same environment everywhere.** CI, a future second user's machine, and eventual hosting all run the same images. That reduces "works on my machine" problems.
- **Clean test isolation.** The `db` container also creates a separate `librarian_test` database (`docker/postgres/init/`), so tests can wipe and rebuild tables without touching your real data.

**Things to know.**

- Your source folders are mounted into the containers, so code edits reload live without a rebuild. Rebuild (`--build`) after changing dependencies (`pyproject.toml`, `package.json`).
- Secrets come from `.env.local`, which Compose loads at startup. Nothing secret is baked into an image.
- Database data lives in a named volume (`pgdata`). It survives `docker compose down`. `docker compose down -v` deletes it.
- On Windows/WSL, Docker Desktop needs WSL integration turned on for your distro, and your user must be in the `docker` group.

Related decisions: [0004](decisions/0004-multi-user-ready-staged-infrastructure.md) (staged infrastructure), [0009](decisions/0009-backend-runtime.md) (FastAPI), [0010](decisions/0010-task-queue.md) (Celery and Redis), [0011](decisions/0011-vector-store.md) (pgvector).

## FastAPI

**What it is.** FastAPI is a Python web framework for building APIs. You write ordinary Python functions, mark them with a route such as `@app.get("/me")`, and FastAPI turns them into HTTP endpoints. It uses Python type hints and Pydantic models to validate incoming data and shape responses, and it generates interactive API docs automatically.

**What it does here.**

- `backend/app/main.py` builds the app (`create_app()`). It's served by Uvicorn on port 8000. Current endpoints are `/health` (a liveness check, no sign-in needed) and `/me` (returns the signed-in user's ID).
- **All business logic lives here**, not in Next.js. The front end only displays data and calls this API through `frontend/lib/api.ts`.
- **Auth on every request.** Endpoints that take the `CurrentUser` dependency (`backend/app/auth.py`) reject any request without a valid Clerk token.
- **CORS** is set so only the front-end origins in `CORS_ORIGINS` can call the API from a browser.
- Later phases add ingestion endpoints, search, the feed, graph queries, and WebSockets for live job progress.

**Why the project needs it.**

- **Python is where the AI and data tools are.** The Gemini and Anthropic SDKs, SQLAlchemy, pgvector, NetworkX, and Celery are all Python. Keeping the API in Python means one language for all backend logic.
- **Built-in validation.** Pydantic checks request data and LLM output before anything is written (spec §6).
- **Async and WebSockets.** FastAPI handles many slow network calls at once and supports WebSockets natively, which job progress needs.

**Things to know.**

- With the stack running, interactive API docs are at http://localhost:8000/docs.
- In Docker, the backend runs with `--reload`, so code edits restart it automatically.
- Start every database query with `scoped(Model, user_id)` from `backend/app/scoping.py`.

Related decisions: [0009](decisions/0009-backend-runtime.md) (FastAPI), [0012](decisions/0012-auth-provider.md) (Clerk tokens verified on every request).

## Linting

**What it is.** A *linter* reads source code without running it and flags likely bugs, unsafe patterns, and style problems, such as an unused variable, an import that's never used, or a security risk. "Lint" is the name for those findings, and "linting" is running the check.

**What it does here.** Each half of the project has its own linter:

| Where | Tool | Command |
| --- | --- | --- |
| Backend (Python) | Ruff (see [Ruff](#ruff)) | `uv run ruff check .` from `backend/` |
| Front end (TypeScript/React) | ESLint, with Next.js's recommended rules (`frontend/eslint.config.mjs`) | `npm run lint` from `frontend/` |

The front-end rules include Next.js's Core Web Vitals checks (for example, using `next/image` and `next/link` correctly) and React hooks rules.

**Why the project needs it.**

- **Catches mistakes before they run.** Many bugs, such as a typo'd variable or a missing `await`, show up as lint errors in seconds, before tests or a browser.
- **Consistent code.** Code written by different people and by AI assistants follows the same rules.
- **CI enforces it.** CI runs both linters on every PR and push to `main`. A lint error fails the build.

**Things to know.** Run lint before committing. Many findings can be fixed automatically: `uv run ruff check --fix .` for the backend, `npx eslint --fix .` for the front end.

## Playwright

**What it is.** Playwright is a library for controlling a real web browser from code. It can open a page in *headless* Chromium (a browser with no window), let the page's JavaScript run, and hand back the finished HTML.

**What it does here.** Some sites send an almost empty page and build the article in the browser with JavaScript. A plain HTTP fetch of those sites returns nothing to read. When a fetched page has fewer than 200 words *and* looks like a JavaScript app shell, `backend/app/ingest/browser.py` loads it in headless Chromium and extracts the text again. Every request the page makes goes through the same safety check as normal fetches, and images, media, and fonts are skipped.

**Why the project needs it.**

- **JavaScript-built pages are common.** Without a browser, those items would arrive empty or fail.
- **It's a fallback, not the default.** Most pages extract fine from plain HTML, which is much faster. The browser runs only when it's needed.

**Things to know.**

- Chromium is installed **only in the worker image** (the Dockerfile's `worker` target). It adds about 900 MB, and the API never needs it. Run `scripts/check_fetch.py` in the worker container so the fallback is available.
- Tests never start a browser. They use a fake renderer.
- Paywalled pages are not the browser's job. They're captured by the Chrome extension in Phase 8.

Related decisions: [0016](decisions/0016-fetch-and-clean.md) (fetch and clean stack).

## Ruff

**What it is.** Ruff is a very fast Python linter and code formatter, written in Rust. It replaces several older tools (Flake8, isort, Black, Bandit, and others) with one.

**What it does here.** Ruff has two jobs, both configured in `backend/pyproject.toml`:

1. **Linting** (`uv run ruff check .`). The enabled rule sets are:
   - `E`, `F`: basic errors and bugs (pycodestyle, Pyflakes)
   - `I`: import sorting
   - `B`: common bug patterns (flake8-bugbear)
   - `UP`: modern Python 3.11 syntax
   - `S`: security checks (flake8-bandit), such as hardcoded passwords or unsafe calls. `S101` (`assert`) is allowed, and tests may use dummy passwords.
   - `ASYNC`: mistakes in async code, such as blocking calls inside `async` functions
2. **Formatting** (`uv run ruff format .`). It rewrites code into one consistent style, with lines up to 100 characters. CI runs `ruff format --check .`, which fails if any file isn't formatted.

**Why the project needs it.**

- **Security rules matter here.** The app handles API keys, user data, and scraped content. The `S` rules catch risky patterns early.
- **No style debates.** The formatter decides layout, so diffs show real changes only.
- **Speed.** It checks the whole backend in well under a second, so it's cheap to run often.

**Things to know.** Before committing, run `uv run ruff format . && uv run ruff check --fix .` from `backend/`. Ruff is a dev dependency, installed by `uv sync`.

## Type checking

**What it is.** Type checking verifies that values are used consistently with their declared types without running the code. For example, it catches passing a number where a string is expected, or reading a field that doesn't exist on an object. In this project, "typecheck" means running the TypeScript compiler (`tsc`) in check-only mode.

**What it does here.**

- `npm run typecheck` (from `frontend/`) runs `tsc --noEmit`. It checks every TypeScript file and writes no output files.
- `frontend/tsconfig.json` has `strict` mode on, the strictest standard setting. It requires handling `null` and `undefined` explicitly, among other checks.
- `npx next typegen` generates type files for Next.js routes. Run it first on a fresh checkout, or typecheck will report missing types. CI runs both.
- The backend isn't type-checked by a separate tool yet. It relies on type hints, Pydantic validation, Ruff, and tests.

**Why the project needs it.**

- **The front end talks to an API.** Typed request and response shapes in `frontend/lib/api.ts` catch mismatches with the backend at build time instead of in the browser.
- **Safer changes.** When a type changes, the checker lists every place that needs updating.
- **CI enforces it.** A type error fails the build, just like a lint error.

**Things to know.** `npm run build` also type-checks, but `npm run typecheck` is faster and doesn't need build settings, so use it while working.
