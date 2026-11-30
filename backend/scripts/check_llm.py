"""Live check for Gemini and Claude (Anthropic API). Manual use only, never in the test suite.

Usage: uv run python -m scripts.check_llm --clerk-user-id <your Clerk user ID>
(sign in once through the app first so your users row exists)
"""

import argparse
import sys
import uuid

from sqlalchemy import select

from app.config import get_settings
from app.db import session_scope
from app.llm import ClaudeClient, GeminiClient, LlmContext
from app.models import LlmCall, User
from app.scoping import scoped


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--clerk-user-id", required=True)
    args = parser.parse_args()
    settings = get_settings()

    with session_scope() as db:
        user = db.execute(
            select(User).where(User.clerk_user_id == args.clerk_user_id)
        ).scalar_one_or_none()
        if user is None:
            print("No user with that Clerk ID. Sign in through the app first.")
            return 1
        user_id = user.id

    ctx = LlmContext(user_id=user_id, job_id=f"check-llm-{uuid.uuid4()}")
    ok = True

    checks = [
        (
            f"Gemini generate ({settings.gemini_extraction_model})",
            lambda: GeminiClient().generate(ctx, "Reply with the single word: ready"),
        ),
        (
            f"Gemini embed ({settings.gemini_embedding_model})",
            lambda: f"{len(GeminiClient().embed(ctx, ['hello'])[0])} dims",
        ),
        (
            f"Claude message ({settings.claude_sonnet_model})",
            lambda: ClaudeClient().message(
                ctx, "Reply with the single word: ready", max_tokens=256, effort="low"
            ),
        ),
    ]
    for label, fn in checks:
        try:
            print(f"OK    {label}: {str(fn()).strip()[:60]}", flush=True)
        except Exception as exc:
            ok = False
            print(f"FAIL  {label}: {type(exc).__name__}: {exc}", flush=True)

    with session_scope() as db:
        rows = db.execute(scoped(LlmCall, user_id).where(LlmCall.job_id == ctx.job_id)).scalars()
        for r in rows:
            print(
                f"logged {r.provider}/{r.operation} {r.status} "
                f"in={r.input_tokens} out={r.output_tokens} {r.latency_ms}ms"
            )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
