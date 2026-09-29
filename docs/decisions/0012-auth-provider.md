# 0012: Auth provider is Clerk

- **Status:** Accepted
- **Date:** 2026-09-29
- **Affects:** Phase 0 sign-in, Phase 8 extension auth, Stage 2 invite-only sign-up

## Decision

Use Clerk for sign-in. The Next.js front end handles sign-in through Clerk, and the FastAPI backend verifies Clerk-issued tokens on every request. The browser extension (Phase 8) authenticates through Clerk as well.

Store the Clerk user ID as a separate column mapped to the app's own `user_id`, rather than using the Clerk ID as the primary user key. This keeps a future auth provider change contained.

## Rationale

- Smooth Next.js integration, and standard tokens that a Python backend can verify.
- Supports browser extensions, which Phase 8 needs.
- Supports invite-only sign-up for Stage 2 (0004).

## Alternatives considered

- Supabase Auth (a good fit if Supabase also hosted Postgres; not chosen for now)
- Auth.js (lives inside Next.js, which makes sharing sessions with a Python backend and an extension harder)
