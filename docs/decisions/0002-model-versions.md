# 0002: Model versions

- **Status:** Accepted
- **Date:** 2026-09-28
- **Affects:** Phase 0 config, Phase 1 and 3 pipelines, Phase 9 cost tracking

## Decision

Pin exact model IDs for the heavy-lift and reasoning engines in config, set to the current versions when each phase is built. Current as of this entry: `gemini-3.8-flash` and `claude-sonnet-5-5`. Any upgrade reruns the schema tests before it ships.

## Rationale

- The original spec's versions are outdated; Gemini 2.0 Flash was retired on June 1, 2026.
- Google ships new Flash versions roughly monthly. Exact IDs keep behavior stable and make every upgrade a deliberate choice.
- "Latest" aliases get repointed to new models without notice, which can silently change extraction behavior.
- A new model can format JSON slightly differently; the Phase 1 schema tests catch this.

## Alternatives considered

- Use the spec's named versions (retired or outdated)
- Use "latest" aliases (unstable)
