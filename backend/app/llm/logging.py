"""Per-call usage logging for cost tracking. Phase 9 adds an observability tool on top."""

import logging
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from app.db import session_scope
from app.llm.context import LlmContext
from app.models import LlmCall

log = logging.getLogger(__name__)


@dataclass
class Usage:
    input_tokens: int | None = None
    output_tokens: int | None = None


Recorder = Callable[[LlmCall], None]


def _write_to_db(row: LlmCall) -> None:
    with session_scope() as session:
        session.add(row)


@contextmanager
def track_call(
    ctx: LlmContext,
    *,
    provider: str,
    operation: str,
    model: str,
    recorder: Recorder | None = None,
) -> Iterator[Usage]:
    """Time a call and record it, tagged with user and job, whether it succeeds or fails.

    A failure to record never hides the original call's result or exception.
    """
    usage = Usage()
    started = time.perf_counter()
    error: BaseException | None = None
    try:
        yield usage
    except BaseException as exc:
        error = exc
        raise
    finally:
        row = LlmCall(
            user_id=ctx.user_id,
            job_id=ctx.job_id,
            provider=provider,
            operation=operation,
            model=model,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            latency_ms=int((time.perf_counter() - started) * 1000),
            status="error" if error else "ok",
            error=f"{type(error).__name__}: {error}"[:2000] if error else None,
        )
        try:
            (recorder or _write_to_db)(row)
        except Exception:
            log.exception("failed to record LLM call for job %s", ctx.job_id)
