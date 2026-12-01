"""Gemini client: heavy-lift generation and embeddings (decisions 0001, 0002).

Prompts sent here must contain nothing user-specific (decision 0005). Only the
LlmContext tag, which never reaches the model, identifies the user.
"""

from functools import lru_cache
from typing import Any

from google import genai
from google.genai import types

from app.config import Settings, get_settings
from app.llm.context import LlmContext
from app.llm.logging import Recorder, track_call

# Transient statuses worth retrying (overload and deadline errors are common on new models).
RETRY_STATUSES = [408, 429, 500, 502, 503, 504]


@lru_cache
def _client(api_key: str, timeout_seconds: float, max_retries: int) -> genai.Client:
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=int(timeout_seconds * 1000),  # milliseconds
            retry_options=types.HttpRetryOptions(
                attempts=max_retries + 1, http_status_codes=RETRY_STATUSES
            ),
        ),
    )


class GeminiClient:
    def __init__(
        self,
        settings: Settings | None = None,
        client: genai.Client | None = None,
        recorder: Recorder | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._sdk = client
        self._recorder = recorder

    @property
    def sdk(self) -> genai.Client:
        if self._sdk is None:
            if not self.settings.gemini_api_key:
                raise RuntimeError("GEMINI_API_KEY is not configured")
            self._sdk = _client(
                self.settings.gemini_api_key,
                self.settings.gemini_timeout_seconds,
                self.settings.llm_max_retries,
            )
        return self._sdk

    def generate(
        self,
        ctx: LlmContext,
        contents: str | list[str],
        *,
        system_instruction: str | None = None,
        response_mime_type: str | None = None,
        response_schema: dict[str, Any] | None = None,
        temperature: float | None = None,
    ) -> str:
        """Generate text. With `response_schema` (a JSON Schema dict), Gemini constrains its
        output to that shape; callers must still validate it with Pydantic (spec §6)."""
        model = self.settings.gemini_extraction_model
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type=response_mime_type,
            response_json_schema=response_schema,
            temperature=temperature,
        )
        with track_call(
            ctx, provider="gemini", operation="generate", model=model, recorder=self._recorder
        ) as usage:
            response = self.sdk.models.generate_content(
                model=model, contents=contents, config=config
            )
            meta = response.usage_metadata
            if meta is not None:
                usage.input_tokens = meta.prompt_token_count
                usage.output_tokens = meta.candidates_token_count
            return response.text or ""

    def embed(
        self,
        ctx: LlmContext,
        texts: list[str],
        *,
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> list[list[float]]:
        """Embed texts at the configured dimensionality. Search queries use RETRIEVAL_QUERY."""
        model = self.settings.gemini_embedding_model
        dims = self.settings.embedding_dimensions
        config = types.EmbedContentConfig(output_dimensionality=dims, task_type=task_type)
        with track_call(
            ctx, provider="gemini", operation="embed", model=model, recorder=self._recorder
        ) as usage:
            response = self.sdk.models.embed_content(model=model, contents=texts, config=config)
            meta = getattr(response, "usage_metadata", None)
            if meta is not None:
                usage.input_tokens = getattr(meta, "prompt_token_count", None)
            vectors = [list(e.values or []) for e in (response.embeddings or [])]
            for v in vectors:
                if len(v) != dims:
                    raise ValueError(f"expected {dims}-dim embedding, got {len(v)}")
            return vectors
