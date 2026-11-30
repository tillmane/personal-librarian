"""Fetch and clean (Phase 1, Step 1; decision 0016).

Entry points, one per way content arrives:

- `fetch_url(url)`: a public web page, PDF link, or YouTube link (arrival `public_fetch`)
- `from_upload(data, filename)`: an uploaded PDF (arrival `upload`)
- `from_paste(text)`: pasted text or markdown (arrival `paste`)

Each returns a `CleanDocument`. Nothing here calls an LLM or writes to the database.
"""

import re

import httpx

from app.ingest.browser import Renderer, default_renderer
from app.ingest.clean import build_document_text, fingerprint, normalize_text, word_count
from app.ingest.errors import FetchError, InvalidInputError, NoContentError
from app.ingest.pdf import extract_pdf
from app.ingest.types import (
    ArrivalMethod,
    CleanDocument,
    DocFormat,
    Segment,
    SegmentKind,
)
from app.ingest.urls import canonicalize, parse_http_url, youtube_video_id
from app.ingest.web import extract_with_fallback, fetch_page, is_pdf_response
from app.ingest.youtube import TranscriptApi, fetch_youtube

__all__ = [
    "ArrivalMethod",
    "CleanDocument",
    "DocFormat",
    "FetchError",
    "Segment",
    "SegmentKind",
    "fetch_url",
    "from_paste",
    "from_upload",
]

_USE_DEFAULT = object()
_MD_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_MD_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.+)$")


def fetch_url(
    url: str,
    *,
    client: httpx.Client | None = None,
    renderer: Renderer | None | object = _USE_DEFAULT,
    transcript_api: TranscriptApi | None = None,
) -> CleanDocument:
    """Fetch a public URL and return its cleaned content.

    Pass `renderer=None` to turn off the headless-browser fallback.
    """
    url = parse_http_url(url)
    video_id = youtube_video_id(url)
    if video_id:
        result = fetch_youtube(video_id, transcript_api=transcript_api, client=client)
        return _document(
            result.segments,
            source_uri=url,
            canonical_url=canonicalize(url),
            arrival=ArrivalMethod.PUBLIC_FETCH,
            format=DocFormat.AUDIO_TRANSCRIPT,
            title=result.title,
            author=result.channel,
            site_name="YouTube",
            favicon_url="https://www.youtube.com/favicon.ico",
            language=result.language,
        )

    response = fetch_page(url, client=client)
    if is_pdf_response(response):
        segments, title, author = extract_pdf(response.body)
        return _document(
            segments,
            source_uri=url,
            canonical_url=canonicalize(response.url),
            arrival=ArrivalMethod.PUBLIC_FETCH,
            format=DocFormat.PDF,
            title=title,
            author=author,
        )

    active_renderer = default_renderer() if renderer is _USE_DEFAULT else renderer
    page, used_browser = extract_with_fallback(response, active_renderer)  # type: ignore[arg-type]
    return _document(
        page.segments,
        source_uri=url,
        canonical_url=page.canonical_url or canonicalize(response.url),
        arrival=ArrivalMethod.PUBLIC_FETCH,
        format=DocFormat.WEBPAGE,
        title=page.title,
        site_name=page.site_name,
        author=page.author,
        published=page.published,
        favicon_url=page.favicon_url,
        language=page.language,
        used_browser_fallback=used_browser,
    )


def from_upload(data: bytes, filename: str) -> CleanDocument:
    """Clean an uploaded file. PDFs only for now."""
    if data[:5] != b"%PDF-":
        raise InvalidInputError(f"Only PDF uploads are supported ({filename!r} isn't a PDF)")
    segments, title, author = extract_pdf(data)
    return _document(
        segments,
        source_uri=f"upload:{filename}",
        arrival=ArrivalMethod.UPLOAD,
        format=DocFormat.PDF,
        title=title,
        author=author,
    )


def from_paste(text: str, *, title: str | None = None) -> CleanDocument:
    """Clean pasted text or markdown. Blank lines split paragraphs; `#` lines are headings."""
    segments: list[Segment] = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        lines = [line for line in block.split("\n") if line.strip()]
        if not lines:
            continue
        if block.lstrip().startswith("```"):
            code = "\n".join(line for line in lines if not line.strip().startswith("```"))
            segments.append(
                Segment(kind=SegmentKind.CODE, text=normalize_text(code, keep_newlines=True))
            )
            continue
        paragraph: list[str] = []
        for line in lines:
            heading = _MD_HEADING.match(line)
            item = _MD_LIST_ITEM.match(line)
            if heading or item:
                if paragraph:
                    segments.append(_paragraph(paragraph))
                    paragraph = []
                if heading:
                    segments.append(
                        Segment(
                            kind=SegmentKind.HEADING,
                            text=normalize_text(heading.group(2)),
                            level=len(heading.group(1)),
                        )
                    )
                else:
                    segments.append(
                        Segment(kind=SegmentKind.LIST_ITEM, text=normalize_text(item.group(1)))  # type: ignore[union-attr]
                    )
            else:
                paragraph.append(line)
        if paragraph:
            segments.append(_paragraph(paragraph))

    if title is None:
        first_heading = next((s for s in segments if s.kind == SegmentKind.HEADING), None)
        title = first_heading.text if first_heading else None
    return _document(
        segments,
        source_uri="paste",
        arrival=ArrivalMethod.PASTE,
        format=DocFormat.MARKDOWN,
        title=normalize_text(title) if title else None,
    )


def _paragraph(lines: list[str]) -> Segment:
    return Segment(kind=SegmentKind.PARAGRAPH, text=normalize_text(" ".join(lines)))


def _document(segments: list[Segment], **fields: object) -> CleanDocument:
    text, placed = build_document_text(segments)
    if not text:
        raise NoContentError("No readable text")
    return CleanDocument(
        text=text,
        segments=placed,
        word_count=word_count(text),
        fingerprint=fingerprint(text),
        **fields,  # type: ignore[arg-type]
    )
