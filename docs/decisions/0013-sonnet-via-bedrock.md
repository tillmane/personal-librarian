# 0013: The app calls Claude Sonnet through AWS Bedrock

- **Status:** Superseded by [0015](0015-sonnet-via-anthropic-api.md)
- **Date:** 2026-09-29
- **Affects:** Phase 0 setup, Phase 3 reasoning engine, Phase 6 feed, Phase 9 secrets and cost tracking

## Decision

The app's reasoning engine calls Claude Sonnet through AWS Bedrock rather than the Anthropic API directly. The Bedrock model ID for the pinned Sonnet version lives in config, following 0002.

Credentials come from an IAM role in hosted environments and a local AWS profile in development. No Anthropic API key is used.

## Rationale

- The owner already uses AWS Bedrock (for Claude Code), so the app's Claude usage lands on the same AWS bill.
- One less API key to manage.
- The code difference from a direct API call is small.

## Implementation notes

- Bedrock doesn't know about app users, so per-user cost tagging (0004) happens in the app's own logging for each call.
- Bedrock model access must be enabled for the chosen model and region before Phase 3.
- Bedrock model IDs differ in format from Anthropic API IDs. Record both in config comments when pinning a version.

## Alternatives considered

- Direct Anthropic API with an API key (as in the original spec)
