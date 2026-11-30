# 0015: The app calls Claude Sonnet through the Anthropic API

- **Status:** Accepted
- **Date:** 2026-11-29
- **Supersedes:** [0013](0013-sonnet-via-bedrock.md)
- **Affects:** Phase 0 setup, Phase 3 reasoning engine, Phase 6 feed, Phase 9 secrets and cost tracking

## Decision

The app's reasoning engine calls Claude Sonnet through the Anthropic API directly, using the official `anthropic` Python SDK. The pinned model ID (`claude-sonnet-5-5`) lives in config as `claude_sonnet_model`, following 0002.

- The API key is `ANTHROPIC_API_KEY`, read by the backend only. It lives in `.env.local` during development and in a secret manager when hosted (Phase 9). It never reaches the front-end bundle or the extension.
- All calls go through `app.llm.ClaudeClient`, which takes an `LlmContext` and logs every call to `llm_calls` with provider `anthropic` (0004).
- Requests enable server-side refusal fallbacks (`fallbacks: "default"`, beta `server-side-fallback-2026-07-01`). A request that is still refused raises `ClaudeRefusalError`, so callers never store an empty reply.
- Both LLM clients set a request timeout and retry transient errors (429 and 5xx). The values are in config.

## Rationale

- 0013 was chosen so the app's Claude usage would share the AWS bill with Claude Code. The owner has since moved Claude Code to the Anthropic API, so a direct key now keeps billing together instead.
- The owner's AWS account has been blocked from Bedrock model access for weeks ("Access to Bedrock models is not allowed for this account"). The block sits at the account level and AWS Support hasn't resolved it. Phase 3 can't wait on it.
- The direct API gets new features on release day, with no wait for Bedrock to catch up.
- The setup is simpler: no IAM policy, AWS profile, `~/.aws` mount, or cross-region inference profile.
- The code difference is small. Only one client module changes, and per-user cost tagging works the same way.

## Consequences

- There is one more secret to manage. Hosted environments need it in a secret manager, where an IAM role would have needed no key.
- Spend is tracked in the Anthropic Console. Set a monthly spend limit there.
- `boto3` and the AWS settings are removed from the backend.

## Alternatives considered

- Keep Bedrock and escalate with AWS Support again (blocked for weeks, no timeline).
- Claude Platform on AWS (Anthropic-operated, billed through AWS). Not chosen: AWS billing is no longer a goal, and the same account-level issue might apply.
