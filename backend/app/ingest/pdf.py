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

    segments: list[Segment] = []
    for number, page in enumerate(pages, start=1):
        try:
            raw = page.extract_text() or ""
        except Exception:  # a single bad page shouldn't sink the document
            log.warning("pdf page %d failed to extract", number, exc_info=True)
            continue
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
