"""Claude Sonnet through the Anthropic API (decision 0015, superseding 0013).

The API key stays server-side: it is read from settings and never reaches the front end.
User context is allowed in these prompts (decision 0005); only the LlmContext tag
identifies the user for cost tracking.
"""

from functools import lru_cache
from typing import Any, Literal

import anthropic

from app.config import Settings, get_settings
from app.llm.context import LlmContext
from app.llm.logging import Recorder, track_call

Effort = Literal["low", "medium", "high", "xhigh", "max"]

# On a safety decline, the API re-runs the request on a fallback model it picks by
# refusal category, inside the same call.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class ClaudeRefusalError(RuntimeError):
    """Raised when the model (and any fallback) declined, so callers never store an empty reply."""

    def __init__(self, category: str | None) -> None:
        super().__init__(f"Claude declined the request (category: {category or 'unspecified'})")
        self.category = category


@lru_cache
def _client(api_key: str, timeout: float, max_retries: int) -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=api_key, timeout=timeout, max_retries=max_retries)


class ClaudeClient:
    def __init__(
        self,
        settings: Settings | None = None,
        client: Any | None = None,
        recorder: Recorder | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._sdk = client
        self._recorder = recorder

    @property
    def sdk(self) -> Any:
        if self._sdk is None:
            if not self.settings.anthropic_api_key:
                raise RuntimeError("ANTHROPIC_API_KEY is not configured")
            self._sdk = _client(
                self.settings.anthropic_api_key,
                self.settings.anthropic_timeout_seconds,
                self.settings.llm_max_retries,
            )
        return self._sdk

    def message(
        self,
        ctx: LlmContext,
        prompt: str,
        *,
        system: str | None = None,
        max_tokens: int = 16000,
        effort: Effort | None = None,
    ) -> str:
        """Send one user turn and return the reply text (thinking blocks are dropped)."""
        model = self.settings.claude_sonnet_model
        kwargs: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
            "betas": [FALLBACK_BETA],
            "fallbacks": "default",
        }
        if system:
            kwargs["system"] = system
        if effort:
            kwargs["output_config"] = {"effort": effort}
        with track_call(
            ctx, provider="anthropic", operation="messages", model=model, recorder=self._recorder
        ) as usage:
            response = self.sdk.beta.messages.create(**kwargs)
            if response.usage is not None:
                usage.input_tokens = response.usage.input_tokens
                usage.output_tokens = response.usage.output_tokens
            if response.stop_reason == "refusal":
                details = getattr(response, "stop_details", None)
                raise ClaudeRefusalError(getattr(details, "category", None))
            return "".join(b.text for b in response.content if b.type == "text")
