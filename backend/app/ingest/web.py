"""Web page fetching and cleaning (decision 0016).

The HTTP response goes through trafilatura, which strips navigation, ads, and other
boilerplate and returns the main content as XML. That XML becomes typed segments
(headings, paragraphs, list items, tables) so chunking can follow the page's structure.
Gemini never sees raw HTML.

If the plain fetch yields little text and the page looks client-rendered, it is
rendered in headless Chromium and extracted again.
"""

import logging
import re
from dataclasses import dataclass, field
from datetime import date
from urllib.parse import urljoin, urlsplit

import httpx
import lxml.html
import trafilatura
from lxml import etree

from app.config import get_settings
from app.ingest.browser import Renderer, RendererUnavailableError
from app.ingest.clean import normalize_text
from app.ingest.errors import (
    FetchError,
    LikelyPaywalledError,
    NoContentError,
    UnsupportedContentError,
)
from app.ingest.safety import FetchedResponse, safe_get
from app.ingest.types import Segment, SegmentKind
from app.ingest.urls import canonicalize, parse_http_url

log = logging.getLogger(__name__)

_HTML_TYPES = {"text/html", "application/xhtml+xml", ""}
_TEXT_TYPES = {"text/plain", "text/markdown"}
_PDF_TYPES = {"application/pdf", "application/x-pdf"}

_XML_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False)

# Markers of a JavaScript app shell that renders its content in the browser.
_JS_SHELL_MARKERS = re.compile(
    r'id=["\'](?:root|app|__next|__nuxt|svelte)["\']|__NEXT_DATA__|window\.__NUXT__|'
    r"ng-version=|data-reactroot|enable javascript|requires javascript",
    re.IGNORECASE,
)
_PAYWALL_MARKERS = re.compile(
    r'class=["\'][^"\']*\b(?:paywall|piano-|tp-modal|subscriber-only|regwall)|'
    r"subscribe to (?:continue|read)|already a subscriber|sign in to (?:continue|read)",
    re.IGNORECASE,
)


@dataclass
class ExtractedPage:
    segments: list[Segment] = field(default_factory=list)
    title: str | None = None
    site_name: str | None = None
    author: str | None = None
    published: date | None = None
    language: str | None = None
    canonical_url: str | None = None
    favicon_url: str | None = None

    @property
    def word_count(self) -> int:
        return sum(len(s.text.split()) for s in self.segments)


def is_pdf_response(response: FetchedResponse) -> bool:
    return response.content_type in _PDF_TYPES or response.body[:5] == b"%PDF-"


def fetch_page(url: str, *, client: httpx.Client | None = None) -> FetchedResponse:
    settings = get_settings()

    def cap(content_type: str) -> int:
        if content_type in _PDF_TYPES:
            return settings.fetch_max_pdf_bytes
        return settings.fetch_max_html_bytes

    return safe_get(
        url, max_bytes=settings.fetch_max_html_bytes, client=client, max_bytes_for_type=cap
    )


def extract_html(html: str | bytes, url: str) -> ExtractedPage:
    """Run main-content extraction and collect page metadata."""
    page = ExtractedPage()
    xml = trafilatura.extract(
        html,
        url=url,
        output_format="xml",
        with_metadata=True,
        include_comments=False,
        include_tables=True,
        include_images=False,
        include_links=False,
        include_formatting=False,
        # "Enable JavaScript" notices aren't content.
        prune_xpath=["//noscript"],
        date_extraction_params={"extensive_search": False, "original_date": True},
    )
    if xml:
        root = etree.fromstring(xml.encode("utf-8"), parser=_XML_PARSER)
        main = root.find("main")
        if main is not None:
            page.segments = _segments_from_main(main)
        page.title = _clean_attr(root.get("title"))
        page.author = _clean_attr(root.get("author"))
        page.site_name = _clean_attr(root.get("sitename"))
        page.published = _parse_date(root.get("date"))

    head = _parse_head(html, url)
    page.title = page.title or head.get("title")
    page.site_name = page.site_name or head.get("site_name")
    page.language = head.get("language")
    page.canonical_url = head.get("canonical")
    page.favicon_url = head.get("favicon")
    return page


def looks_client_rendered(html: str | bytes) -> bool:
    text = html.decode("utf-8", "ignore") if isinstance(html, bytes) else html
    return bool(_JS_SHELL_MARKERS.search(text[:500_000]))


def looks_paywalled(html: str | bytes) -> bool:
    text = html.decode("utf-8", "ignore") if isinstance(html, bytes) else html
    sample = text[:1_000_000]
    if '"isAccessibleForFree"' in sample and re.search(
        r'"isAccessibleForFree"\s*:\s*"?false', sample, re.IGNORECASE
    ):
        return True
    return bool(_PAYWALL_MARKERS.search(sample))


def extract_with_fallback(
    response: FetchedResponse, renderer: Renderer | None
) -> tuple[ExtractedPage, bool]:
    """Extract the page; re-render with the browser when it's thin and JS-built.

    Returns (page, used_browser_fallback). Raises LikelyPaywalledError when a thin page
    shows paywall markers, and NoContentError when nothing usable is found.
    """
    settings = get_settings()
    if response.content_type in _TEXT_TYPES:
        return _plain_text_page(response), False
    if response.content_type not in _HTML_TYPES:
        raise UnsupportedContentError(f"Unsupported content type {response.content_type!r}")

    page = extract_html(response.body, response.url)
    used_browser = False
    thin = page.word_count < settings.fetch_min_words

    if thin and looks_paywalled(response.body):
        raise LikelyPaywalledError(
            f"{response.url} shows paywall markers; use the extension to capture it"
        )

    if thin and renderer is not None and looks_client_rendered(response.body):
        try:
            rendered_html = renderer.render(response.url)
        except RendererUnavailableError:
            log.info("browser fallback unavailable for %s", response.url)
        except FetchError:
            raise
        except Exception:
            log.warning("browser fallback failed for %s", response.url, exc_info=True)
        else:
            rendered = extract_html(rendered_html, response.url)
            if rendered.word_count > page.word_count:
                page, used_browser = rendered, True

    if not page.segments:
        raise NoContentError(f"No readable content found at {response.url}")
    return page, used_browser


def _segments_from_main(main: etree._Element) -> list[Segment]:
    segments: list[Segment] = []
    for el in main:
        tag = el.tag if isinstance(el.tag, str) else ""
        if tag == "head":
            text = normalize_text("".join(el.itertext()))
            level = _heading_level(el.get("rend"))
            segments.append(Segment(kind=SegmentKind.HEADING, text=text, level=level))
        elif tag == "list":
            for item in el.iter("item"):
                # Nested lists are skipped here; el.iter() yields their items separately.
                text = normalize_text(_all_text(item, skip=("list",)))
                segments.append(Segment(kind=SegmentKind.LIST_ITEM, text=text))
        elif tag == "table":
            rows = []
            for row in el.iter("row"):
                cells = [normalize_text(_all_text(cell)) for cell in row.iter("cell")]
                if any(cells):
                    rows.append(" | ".join(cells))
            segments.append(Segment(kind=SegmentKind.TABLE, text="\n".join(rows)))
        elif tag == "code":
            text = normalize_text(_all_text(el), keep_newlines=True)
            segments.append(Segment(kind=SegmentKind.CODE, text=text))
        elif tag == "quote":
            text = normalize_text(_all_text(el))
            segments.append(Segment(kind=SegmentKind.QUOTE, text=text))
        elif tag in ("graphic", "comments"):
            continue
        else:
            text = normalize_text(_all_text(el))
            segments.append(Segment(kind=SegmentKind.PARAGRAPH, text=text))
    return [s for s in segments if s.text]


def _all_text(el: etree._Element, skip: tuple[str, ...] = ()) -> str:
    """Text of an element and its descendants, skipping subtrees with tags in `skip`.

    <lb/> is a line break inside a paragraph; it becomes a space so words don't fuse.
    """
    parts: list[str] = []

    def walk(node: etree._Element) -> None:
        if node.tag == "lb":
            parts.append(" ")
        elif node.text:
            parts.append(node.text)
        for child in node:
            if child.tag not in skip:
                walk(child)
            if child.tail:
                parts.append(child.tail)

    walk(el)
    return "".join(parts)


def _heading_level(rend: str | None) -> int | None:
    if rend and len(rend) == 2 and rend[0] == "h" and rend[1].isdigit():
        return int(rend[1])
    return None


def _clean_attr(value: str | None) -> str | None:
    if not value:
        return None
    return normalize_text(value) or None


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def _parse_head(html: str | bytes, url: str) -> dict[str, str]:
    """Pull canonical URL, favicon, language, title, and site name from the HTML head."""
    found: dict[str, str] = {}
    try:
        doc = lxml.html.document_fromstring(html)
    except (etree.ParserError, ValueError):
        return found

    lang = doc.get("lang") or doc.get("xml:lang")
    if lang:
        found["language"] = lang.strip().split("-")[0].lower()[:8]

    title = doc.findtext(".//title")
    if title and normalize_text(title):
        found["title"] = normalize_text(title)

    for meta in doc.iter("meta"):
        if (meta.get("property") or meta.get("name") or "").lower() == "og:site_name":
            content = normalize_text(meta.get("content") or "")
            if content:
                found["site_name"] = content
                break

    icon_href = None
    for link in doc.iter("link"):
        rel = (link.get("rel") or "").lower().split()
        href = (link.get("href") or "").strip()
        if not href:
            continue
        if "canonical" in rel and "canonical" not in found:
            absolute = urljoin(url, href)
            try:
                found["canonical"] = canonicalize(absolute)
            except FetchError:
                pass
        if "icon" in rel and icon_href is None:
            icon_href = href
        elif "apple-touch-icon" in rel and icon_href is None:
            icon_href = href

    favicon = urljoin(url, icon_href) if icon_href else None
    if favicon:
        try:
            parse_http_url(favicon)
        except FetchError:
            favicon = None  # data: and other schemes aren't stored
    if not favicon:
        parts = urlsplit(url)
        favicon = f"{parts.scheme}://{parts.netloc}/favicon.ico"
    found["favicon"] = favicon
    return found


def _plain_text_page(response: FetchedResponse) -> ExtractedPage:
    text = response.body.decode(response.charset or "utf-8", errors="replace")
    paragraphs = [normalize_text(p) for p in re.split(r"\n\s*\n", text)]
    segments = [Segment(kind=SegmentKind.PARAGRAPH, text=p) for p in paragraphs if p]
    if not segments:
        raise NoContentError(f"No readable content found at {response.url}")
    return ExtractedPage(segments=segments)
