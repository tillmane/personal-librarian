"""PDF text extraction with page positions (decision 0006)."""

import io
import logging
import re

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.ingest.clean import normalize_text
from app.ingest.errors import InvalidInputError, NoContentError
from app.ingest.types import Segment, SegmentKind

log = logging.getLogger(__name__)

# Fewer words than this across the whole file means no usable text layer (scanned images).
MIN_PDF_WORDS = 20

_HYPHEN_BREAK = re.compile(r"(\w)-\n(?=[a-z])")
_BLANK_LINES = re.compile(r"\n\s*\n")

# Running headers and footers: lines in the first or last EDGE_LINES of a page that repeat
# (ignoring digits) on at least REPEAT_SHARE of pages, and bare page numbers.
EDGE_LINES = 3
REPEAT_SHARE = 0.5
MIN_PAGES_FOR_REPEATS = 3
_DIGITS = re.compile(r"\d+")
_PAGE_NUMBER = re.compile(r"^(?:page\s*)?\d{1,4}(?:\s*(?:of|/)\s*\d{1,4})?$", re.IGNORECASE)


def _edge_key(line: str) -> str:
    return _DIGITS.sub("#", " ".join(line.lower().split()))


def _edge_indexes(lines: list[str]) -> set[int]:
    """Indexes of the first and last EDGE_LINES non-blank lines."""
    filled = [i for i, line in enumerate(lines) if line.strip()]
    return set(filled[:EDGE_LINES]) | set(filled[-EDGE_LINES:])


def strip_running_lines(pages: list[str]) -> list[str]:
    """Remove repeated headers/footers and bare page numbers from each page's raw text.

    Blank lines are kept, since they mark paragraph breaks."""
    split = [page.replace("\r\n", "\n").split("\n") for page in pages]
    counts: dict[str, int] = {}
    for lines in split:
        for key in {_edge_key(lines[i]) for i in _edge_indexes(lines)}:
            counts[key] = counts.get(key, 0) + 1
    pages_with_text = sum(1 for lines in split if any(line.strip() for line in lines))
    threshold = max(MIN_PAGES_FOR_REPEATS, pages_with_text * REPEAT_SHARE)
    repeated = {key for key, count in counts.items() if count >= threshold}

    cleaned: list[str] = []
    for lines in split:
        edges = _edge_indexes(lines)
        kept = [
            line
            for i, line in enumerate(lines)
            if i not in edges
            or (_edge_key(line) not in repeated and not _PAGE_NUMBER.match(line.strip()))
        ]
        cleaned.append("\n".join(kept))
    return cleaned


def _clean_page(raw: str) -> str:
    """Rejoin words hyphenated across lines, keep blank-line paragraph breaks as single
    newlines, and flatten the remaining hard line wraps into spaces."""
    text = _HYPHEN_BREAK.sub(r"\1", raw.replace("\r\n", "\n"))
    paragraphs = [normalize_text(p) for p in _BLANK_LINES.split(text)]
    return "\n".join(p for p in paragraphs if p)


def extract_pdf(data: bytes) -> tuple[list[Segment], str | None, str | None]:
    """Return (page segments, title, author) for a PDF.

    One segment per page that has text, carrying its 1-based page number. Raises
    NoContentError when the file has no usable text layer (OCR is out of scope).
    """
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise NoContentError("The PDF is password-protected")
        pages = list(reader.pages)
    except PdfReadError as exc:
        raise InvalidInputError(f"Could not read the PDF: {exc}") from exc

    raw_pages: list[str] = []
    for number, page in enumerate(pages, start=1):
        try:
            raw_pages.append(page.extract_text() or "")
        except Exception:  # a single bad page shouldn't sink the document
            log.warning("pdf page %d failed to extract", number, exc_info=True)
            raw_pages.append("")

    segments: list[Segment] = []
    for number, raw in enumerate(strip_running_lines(raw_pages), start=1):
        text = _clean_page(raw)
        if text:
            segments.append(Segment(kind=SegmentKind.PAGE, text=text, page=number))

    total_words = sum(len(s.text.split()) for s in segments)
    if total_words < MIN_PDF_WORDS:
        raise NoContentError(
            "The PDF has no usable text layer (it may be scanned images; OCR isn't supported)"
        )

    title = author = None
    try:
        meta = reader.metadata
        if meta is not None:
            title = normalize_text(meta.title or "") or None
            author = normalize_text(meta.author or "") or None
    except Exception:
        log.debug("pdf metadata unreadable", exc_info=True)
    return segments, title, author
