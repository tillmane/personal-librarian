# Reference: supporting tools

Short explainers for the tools the app depends on that aren't part of the app's own code. Each one covers what the tool is, what it does here, and why the project needs it. For the reasoning behind each choice, follow the linked decision records.

## Docker and Docker Compose

**What it is.** Docker runs software in *containers*. A container is an isolated, packaged environment that holds a program plus everything the program needs, such as the right Python or Node version, system libraries, and a database server. Docker Compose starts several containers together from one file (`docker-compose.yml`) and connects them on a private network.

**What it does here.** One command, `docker compose up --build`, starts the whole local stack:

| Service | What runs in it | Port |
| --- | --- | --- |
| `db` | PostgreSQL 16 with the pgvector extension. It holds content, users, embeddings, and the knowledge graph. | 5432 |
| `redis` | Redis, the message broker that hands background jobs to the worker. | 6379 |
| `backend` | The FastAPI app. It runs database migrations on startup, then serves the API. | 8000 |
| `worker` | A Celery worker that runs slow jobs off the request path, such as fetching, LLM extraction, and graph analysis. It uses the same code and image as `backend`. | none |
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
