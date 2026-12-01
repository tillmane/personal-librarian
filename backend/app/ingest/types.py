"""Data shapes for fetched and cleaned content (Phase 1, Step 1).

A `CleanDocument` is the output of every fetcher. It holds cleaned text only (no raw
HTML, decision 0005), plus segments that record where each structural piece starts, so
chunking in Step 3 can split on structure and keep positions (decision 0006).
"""

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field


class ArrivalMethod(StrEnum):
    """How an item reached the system (decision 0005)."""

    PUBLIC_FETCH = "public_fetch"
    EXTENSION = "extension"
    UPLOAD = "upload"
    PASTE = "paste"


class DocFormat(StrEnum):
    """Document format (spec Appendix A)."""

    WEBPAGE = "webpage"
    PDF = "pdf"
    AUDIO_TRANSCRIPT = "audio_transcript"
    MARKDOWN = "markdown"


class SegmentKind(StrEnum):
    HEADING = "heading"
    PARAGRAPH = "paragraph"
    LIST_ITEM = "list_item"
    TABLE = "table"
    QUOTE = "quote"
    CODE = "code"
    PAGE = "page"
    CAPTION = "caption"


class Segment(BaseModel):
    """One structural piece of the cleaned text.

    `start_char` is the offset of this segment's text in `CleanDocument.text`. `page`
    (PDF, 1-based) and `start_seconds` (transcripts) are set when the source has them.
    """

    kind: SegmentKind
    text: str
    start_char: int = 0
    level: int | None = None  # heading level, 1-6
    page: int | None = None
    start_seconds: float | None = None


class CleanDocument(BaseModel):
    source_uri: str  # what the user gave: URL, or "upload:<filename>" / "paste"
    canonical_url: str | None = None
    arrival: ArrivalMethod
    format: DocFormat
    title: str | None = None
    site_name: str | None = None
    author: str | None = None
    published: date | None = None
    favicon_url: str | None = None
    language: str | None = None
    text: str
    segments: list[Segment]
    word_count: int
    fingerprint: str = Field(description="SHA-256 hex of the cleaned text")
    used_browser_fallback: bool = False
