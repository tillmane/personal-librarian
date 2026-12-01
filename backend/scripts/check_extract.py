"""Live check for extraction (Phase 1, Step 2). Manual use only, never in the test suite.

Fetches each sample in testdata/ (or the URLs given), sends it to Gemini, and prints the
validated extraction. It makes real Gemini calls (a few cents for a dozen items), each
tagged with your user ID and one job ID. Run it in the worker container:

    docker compose exec -T worker python -m scripts.check_extract --clerk-user-id <id>
    docker compose exec -T worker python -m scripts.check_extract --clerk-user-id <id> URL ...

(sign in once through the app first so your users row exists)
"""

import argparse
import sys
import time
import uuid

from sqlalchemy import select

from app.config import get_settings
from app.db import session_scope
from app.extraction import ExtractionError, ExtractionResult, extract
from app.ingest import CleanDocument, FetchError, fetch_url, from_upload
from app.llm import GeminiClient, LlmContext
from app.models import LlmCall, User
from app.scoping import scoped
from scripts.check_fetch import TESTDATA, _read_urls


def _say(line: str = "") -> None:
    print(line, flush=True)  # docker compose exec buffers stdout otherwise


def _report(label: str, doc: CleanDocument, result: ExtractionResult, elapsed: float) -> None:
    e = result.extraction
    fit = (
        e.category_fit
        if e.category_fit == "strong"
        else f"WEAK -> suggests {e.suggested_category!r}"
    )
    _say(f"OK    {label}  ({elapsed:.1f}s, attempts={result.attempts})")
    _say(f"      title:    {e.title}")
    _say(f"      summary:  {e.summary}")
    _say(f"      category: {e.category} ({fit})")
    _say(f"      intent:   {e.intent}")
    _say(f"      input:    {result.input_chars} chars{' (TRUNCATED)' if result.truncated else ''}")
    _say(f"      terms ({len(e.terms)}, {result.dropped_ungrounded} ungrounded dropped):")
    for term in e.terms:
        _say(f"        - {term.term}: {term.definition}")
    entities = ", ".join(f"{x.name} [{x.type}]" for x in e.entities)
    _say(f"      entities ({len(e.entities)}): {entities}")
    _say(f"      source title: {doc.title!r}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("urls", nargs="*", help="URLs to check instead of testdata/")
    parser.add_argument("--clerk-user-id", required=True)
    args = parser.parse_args()
    settings = get_settings()

    with session_scope() as db:
        user = db.execute(
            select(User).where(User.clerk_user_id == args.clerk_user_id)
        ).scalar_one_or_none()
        if user is None:
            _say("No user with that Clerk ID. Sign in through the app first.")
            return 1
        user_id = user.id

    ctx = LlmContext(user_id=user_id, job_id=f"check-extract-{uuid.uuid4()}")
    gemini = GeminiClient(settings)
    _say(f"model={settings.gemini_extraction_model}  job={ctx.job_id}\n")

    sources: list[tuple[str, object]] = [
        (u, u) for u in (args.urls or _read_urls(TESTDATA / "urls.txt"))
    ]
    if not args.urls:
        sources += [(p.name, p) for p in sorted(TESTDATA.glob("*.pdf"))]
    if not sources:
        _say(f"Nothing to check. Add URLs to {TESTDATA / 'urls.txt'} or PDFs to {TESTDATA}.")
        return 1

    failures = 0
    suggestions: list[tuple[str, str]] = []
    for label, source in sources:
        start = time.monotonic()
        try:
            if isinstance(source, str):
                doc = fetch_url(source)
            else:
                doc = from_upload(source.read_bytes(), source.name)  # type: ignore[attr-defined]
        except FetchError as exc:
            _say(f"SKIP  {label}\n      fetch failed: {type(exc).__name__}")
            continue
        try:
            result = extract(doc, ctx, gemini, settings=settings)
        except ExtractionError as exc:
            failures += 1
            _say(f"FAIL  {label}\n      {exc}")
            continue
        except Exception as exc:  # API errors, timeouts
            failures += 1
            _say(f"FAIL  {label}\n      {type(exc).__name__}: {exc}")
            continue
        _report(label, doc, result, time.monotonic() - start)
        if result.extraction.suggested_category:
            suggestions.append((result.extraction.suggested_category, result.extraction.title))

    _say("\nSuggested new categories:")
    for suggestion, title in suggestions or [("(none)", "")]:
        _say(f"  - {suggestion}{'  <- ' + title if title else ''}")

    with session_scope() as db:
        rows = list(
            db.execute(scoped(LlmCall, user_id).where(LlmCall.job_id == ctx.job_id)).scalars()
        )
    tokens_in = sum(r.input_tokens or 0 for r in rows)
    tokens_out = sum(r.output_tokens or 0 for r in rows)
    errors = sum(1 for r in rows if r.status != "ok")
    _say(f"\nGemini calls: {len(rows)} ({errors} errors), tokens in={tokens_in} out={tokens_out}")
    _say(f"Extraction failures: {failures}")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
