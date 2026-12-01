import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.config import Settings
from app.llm import ClaudeClient, ClaudeRefusalError, GeminiClient, LlmContext
from app.llm.claude import FALLBACK_BETA
from app.models import LlmCall

CTX = LlmContext(user_id=uuid.uuid4(), job_id="job-1")


@pytest.fixture
def settings() -> Settings:
    return Settings(
        gemini_api_key="test",
        gemini_extraction_model="gemini-test-flash",
        gemini_embedding_model="gemini-embedding-test",
        embedding_dimensions=1536,
        claude_sonnet_model="claude-test-sonnet",
    )


@pytest.fixture
def recorded() -> list[LlmCall]:
    return []


def test_context_requires_uuid_and_job() -> None:
    with pytest.raises(TypeError):
        LlmContext(user_id="not-a-uuid", job_id="j")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        LlmContext(user_id=uuid.uuid4(), job_id="")


def test_gemini_generate_uses_config_model_and_logs(settings, recorded) -> None:
    sdk = MagicMock()
    sdk.models.generate_content.return_value = SimpleNamespace(
        text="hi", usage_metadata=SimpleNamespace(prompt_token_count=7, candidates_token_count=2)
    )
    out = GeminiClient(settings, client=sdk, recorder=recorded.append).generate(CTX, "prompt")

    assert out == "hi"
    assert sdk.models.generate_content.call_args.kwargs["model"] == "gemini-test-flash"
    (row,) = recorded
    assert (row.user_id, row.job_id, row.provider, row.operation) == (
        CTX.user_id,
        "job-1",
        "gemini",
        "generate",
    )
    assert (row.input_tokens, row.output_tokens, row.status) == (7, 2, "ok")


def test_gemini_generate_passes_schema_and_temperature(settings, recorded) -> None:
    sdk = MagicMock()
    sdk.models.generate_content.return_value = SimpleNamespace(text="{}", usage_metadata=None)
    schema = {"type": "object", "properties": {"title": {"type": "string"}}}
    GeminiClient(settings, client=sdk, recorder=recorded.append).generate(
        CTX,
        "prompt",
        response_mime_type="application/json",
        response_schema=schema,
        temperature=0.2,
    )
    config = sdk.models.generate_content.call_args.kwargs["config"]
    assert config.response_json_schema == schema
    assert config.response_mime_type == "application/json"
    assert config.temperature == 0.2


def test_gemini_embed_always_sends_dimensionality(settings, recorded) -> None:
    sdk = MagicMock()
    sdk.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=[0.1] * 1536)], usage_metadata=None
    )
    vecs = GeminiClient(settings, client=sdk, recorder=recorded.append).embed(
        CTX, ["q"], task_type="RETRIEVAL_QUERY"
    )

    kwargs = sdk.models.embed_content.call_args.kwargs
    assert kwargs["model"] == "gemini-embedding-test"
    assert kwargs["config"].output_dimensionality == 1536
    assert kwargs["config"].task_type == "RETRIEVAL_QUERY"
    assert len(vecs[0]) == 1536
    assert recorded[0].operation == "embed"


def test_gemini_embed_rejects_wrong_dimensions(settings, recorded) -> None:
    sdk = MagicMock()
    sdk.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=[0.1] * 768)], usage_metadata=None
    )
    with pytest.raises(ValueError):
        GeminiClient(settings, client=sdk, recorder=recorded.append).embed(CTX, ["q"])
    assert recorded[0].status == "error"


def _claude_response(text="ready", *, stop_reason="end_turn", usage=(11, 1), stop_details=None):
    return SimpleNamespace(
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=text),
        ],
        stop_reason=stop_reason,
        stop_details=stop_details,
        usage=SimpleNamespace(input_tokens=usage[0], output_tokens=usage[1]) if usage else None,
    )


def test_claude_message_uses_config_model_and_logs(settings, recorded) -> None:
    sdk = MagicMock()
    sdk.beta.messages.create.return_value = _claude_response()
    out = ClaudeClient(settings, client=sdk, recorder=recorded.append).message(
        CTX, "p", system="s", max_tokens=5, effort="low"
    )

    kwargs = sdk.beta.messages.create.call_args.kwargs
    assert out == "ready"  # thinking blocks are dropped
    assert kwargs["model"] == "claude-test-sonnet"
    assert kwargs["system"] == "s"
    assert kwargs["max_tokens"] == 5
    assert kwargs["output_config"] == {"effort": "low"}
    assert kwargs["messages"] == [{"role": "user", "content": "p"}]
    assert (kwargs["betas"], kwargs["fallbacks"]) == ([FALLBACK_BETA], "default")
    (row,) = recorded
    assert (row.user_id, row.job_id, row.provider, row.operation) == (
        CTX.user_id,
        "job-1",
        "anthropic",
        "messages",
    )
    assert (row.input_tokens, row.output_tokens, row.status) == (11, 1, "ok")


def test_claude_refusal_raises_and_logs_error(settings, recorded) -> None:
    sdk = MagicMock()
    sdk.beta.messages.create.return_value = _claude_response(
        "", stop_reason="refusal", stop_details=SimpleNamespace(category="cyber")
    )
    with pytest.raises(ClaudeRefusalError) as exc_info:
        ClaudeClient(settings, client=sdk, recorder=recorded.append).message(CTX, "p")
    assert exc_info.value.category == "cyber"
    assert recorded[0].status == "error"
    assert recorded[0].input_tokens == 11  # usage is still recorded for cost tracking


def test_claude_requires_api_key() -> None:
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        ClaudeClient(Settings(anthropic_api_key="")).message(CTX, "p")


def test_failed_call_is_logged_and_reraised(settings, recorded) -> None:
    sdk = MagicMock()
    sdk.beta.messages.create.side_effect = RuntimeError("overloaded")
    with pytest.raises(RuntimeError, match="overloaded"):
        ClaudeClient(settings, client=sdk, recorder=recorded.append).message(CTX, "p")
    assert recorded[0].status == "error"
    assert "overloaded" in recorded[0].error
    assert recorded[0].user_id == CTX.user_id


def test_recorder_failure_does_not_mask_result(settings) -> None:
    sdk = MagicMock()
    sdk.beta.messages.create.return_value = _claude_response("ok", usage=None)

    def broken(_row):
        raise RuntimeError("db down")

    assert ClaudeClient(settings, client=sdk, recorder=broken).message(CTX, "p") == "ok"


def test_llm_call_writes_to_db(settings, db, user_id, monkeypatch) -> None:
    """Default recorder persists a tagged row."""
    from app.llm import logging as llm_logging
    from app.scoping import scoped

    def write(row):
        db.add(row)
        db.flush()

    monkeypatch.setattr(llm_logging, "_write_to_db", write)
    sdk = MagicMock()
    sdk.beta.messages.create.return_value = _claude_response("ok", usage=(3, 1))
    ctx = LlmContext(user_id=user_id, job_id="job-db")
    ClaudeClient(settings, client=sdk).message(ctx, "p")
    rows = db.execute(scoped(LlmCall, user_id)).scalars().all()
    assert [(r.job_id, r.input_tokens) for r in rows] == [("job-db", 3)]
