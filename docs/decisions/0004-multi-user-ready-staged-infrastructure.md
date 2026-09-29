# 0004: One user first, multi-user ready; staged infrastructure

- **Status:** Accepted
- **Date:** 2026-09-28
- **Affects:** Phase 0 setup and schema, Phase 8 extension auth, Phase 9 deployment, all data writes and queries

## Decision

Build for one user first, but multi-user ready from day one:

- A `user_id` on every record, and every query filtered by it.
- Hosted auth from the start, even for a single user.
- Every LLM call tagged by user for cost tracking.

Infrastructure grows in three stages, each starting when its trigger occurs:

1. **Proof of concept:** local development plus one small hosted environment. Trigger: start of build.
2. **Trusted testers:** adds staging, invite-only sign-up, per-user quotas, monitoring, and tested backups. Trigger: someone else wants to use it.
3. **Open availability:** the original spec's full production setup. Trigger: sign-ups aren't personally approved, or load outgrows Stage 2.

## Rationale

- Ownership, auth, and cost tracking are cheap now and painful to retrofit. A missed ownership check added later can leak one user's library to another.
- Bigger infrastructure is easy to add later because everything runs in containers.
- Running the full three-environment setup for one user adds cost and upkeep with no benefit.

## Alternatives considered

- Build the spec's full three-environment setup from the start
- Build strictly single-user and retrofit multi-user support later
