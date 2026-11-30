"""Live check for fetch and clean (Phase 1, Step 1). Manual use only, never in the test suite.

Runs every URL in testdata/urls.txt and every PDF in testdata/ through the fetchers and
prints what came out. It makes real network requests. Run it in the worker container so
the headless-browser fallback is available:

    docker compose exec worker python -m scripts.check_fetch
    docker compose exec worker python -m scripts.check_fetch --show-segments 5
    docker compose exec worker python -m scripts.check_fetch https://example.com/one-url
"""

import argparse
import sys
import time
from pathlib import Path

from app.ingest import CleanDocument, FetchError, fetch_url, from_upload

TESTDATA = Path(__file__).resolve().parent.parent / "testdata"


def _say(line: str = "") -> None:
    print(line, flush=True)  # docker compose exec buffers stdout otherwise


def _read_urls(path: Path) -> list[str]:
    if not path.exists():
        return []
    urls = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            urls.append(line)
    return urls


def _report(label: str, doc: CleanDocument, elapsed: float, show_segments: int) -> None:
    kinds: dict[str, int] = {}
    for segment in doc.segments:
        kinds[segment.kind] = kinds.get(segment.kind, 0) + 1
    _say(f"OK    {label}  ({elapsed:.1f}s)")
    _say(f"      format={doc.format}  words={doc.word_count}  segments={len(doc.segments)} {kinds}")
    _say(f"      title={doc.title!r}  site={doc.site_name!r}  author={doc.author!r}")
    _say(f"      published={doc.published}  language={doc.language}")
    _say(f"      canonical={doc.canonical_url}")
    _say(f"      favicon={doc.favicon_url}  browser_fallback={doc.used_browser_fallback}")
    _say(f"      fingerprint={doc.fingerprint[:16]}...")
    preview = doc.text[:300].replace("\n", " / ")
    _say(f"      text: {preview}{'...' if len(doc.text) > 300 else ''}")
    for segment in doc.segments[:show_segments]:
        where = (
            f"p{segment.page}"
            if segment.page
            else f"{segment.start_seconds:.0f}s"
            if segment.start_seconds is not None
            else f"@{segment.start_char}"
        )
        _say(f"        [{segment.kind} {where}] {segment.text[:100]}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("urls", nargs="*", help="URLs to check instead of testdata/urls.txt")
    parser.add_argument("--show-segments", type=int, default=0, metavar="N")
    args = parser.parse_args()

    urls = args.urls or _read_urls(TESTDATA / "urls.txt")
    pdfs = [] if args.urls else sorted(TESTDATA.glob("*.pdf"))
    if not urls and not pdfs:
        _say(f"Nothing to check. Add URLs to {TESTDATA / 'urls.txt'} or PDFs to {TESTDATA}.")
        return 1

    failures = 0
    for url in urls:
        start = time.monotonic()
        try:
            doc = fetch_url(url)
        except FetchError as exc:
            failures += 1
            _say(f"FAIL  {url}\n      {type(exc).__name__}: {exc}")
            continue
        _report(url, doc, time.monotonic() - start, args.show_segments)

    for pdf in pdfs:
        start = time.monotonic()
        try:
            doc = from_upload(pdf.read_bytes(), pdf.name)
        except FetchError as exc:
            failures += 1
            _say(f"FAIL  {pdf.name}\n      {type(exc).__name__}: {exc}")
            continue
        _report(pdf.name, doc, time.monotonic() - start, args.show_segments)

    total = len(urls) + len(pdfs)
    _say(f"\n{total - failures}/{total} succeeded")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
