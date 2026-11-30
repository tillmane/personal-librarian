from datetime import date

import httpx
import pytest
import respx

from app.ingest import fetch_url
from app.ingest.errors import (
    LikelyPaywalledError,
    NoContentError,
    UnsupportedContentError,
)
from app.ingest.types import ArrivalMethod, DocFormat, SegmentKind
from tests.ingest.conftest import FakeRenderer, fixture_text, make_pdf

HTML = {"content-type": "text/html; charset=utf-8"}
URL = "https://gridnotes.example.org/posts/vpp-stability?utm_campaign=feed"


def _serve(url: str, body: str | bytes, headers: dict[str, str] | None = None) -> None:
    content = body.encode("utf-8") if isinstance(body, str) else body
    respx.get(url).mock(return_value=httpx.Response(200, content=content, headers=headers or HTML))


@respx.mock
def test_article_is_cleaned_with_structure_and_metadata() -> None:
    _serve(URL, fixture_text("article.html"))
    doc = fetch_url(URL, renderer=None)

    assert doc.arrival == ArrivalMethod.PUBLIC_FETCH
    assert doc.format == DocFormat.WEBPAGE
    assert doc.source_uri == URL
    assert doc.canonical_url == "https://gridnotes.example.org/posts/vpp-stability"
    assert doc.title == "How Virtual Power Plants Keep the Grid Stable"
    assert doc.site_name == "Grid Notes"
    assert doc.author == "Ada Lovelace"
    assert doc.published == date(2026, 3, 14)
    assert doc.language == "en"
    assert doc.favicon_url == "https://gridnotes.example.org/static/favicon-32.png"
    assert not doc.used_browser_fallback

    # Boilerplate is gone.
    for junk in ("SolarMax", "Newsletter", "Copyright", "Related posts", "dataLayer"):
        assert junk not in doc.text

    # Structure survives as segments, and offsets point at the right text.
    kinds = [s.kind for s in doc.segments]
    assert SegmentKind.HEADING in kinds
    assert SegmentKind.LIST_ITEM in kinds
    assert SegmentKind.TABLE in kinds
    headings = [s.text for s in doc.segments if s.kind == SegmentKind.HEADING]
    assert headings == [
        "How Virtual Power Plants Keep the Grid Stable",
        "Frequency regulation",
        "Challenges",
    ]
    assert any("Battery | Milliseconds" in s.text for s in doc.segments)
    for segment in doc.segments:
        assert doc.text[segment.start_char : segment.start_char + len(segment.text)] == (
            segment.text
        )
    assert doc.word_count > 200
    assert len(doc.fingerprint) == 64


@respx.mock
def test_js_shell_uses_browser_fallback() -> None:
    url = "https://app.example.com/post/1"
    _serve(url, fixture_text("js_shell.html"))
    renderer = FakeRenderer(fixture_text("article.html"))

    doc = fetch_url(url, renderer=renderer)

    assert renderer.calls == [url]
    assert doc.used_browser_fallback
    assert "Frequency regulation" in doc.text


@respx.mock
def test_js_shell_without_browser_has_no_content() -> None:
    url = "https://app.example.com/post/1"
    _serve(url, fixture_text("js_shell.html"))
    with pytest.raises(NoContentError):
        fetch_url(url, renderer=None)


@respx.mock
def test_short_static_page_does_not_trigger_browser() -> None:
    url = "https://blog.example.com/heat-pumps"
    _serve(url, fixture_text("short_post.html"))
    renderer = FakeRenderer(fixture_text("article.html"))

    doc = fetch_url(url, renderer=renderer)

    assert renderer.calls == []
    assert not doc.used_browser_fallback
    assert "Cold-climate heat pumps" in doc.text


@respx.mock
def test_full_article_does_not_trigger_browser() -> None:
    _serve(URL, fixture_text("article.html"))
    renderer = FakeRenderer("<html></html>")
    fetch_url(URL, renderer=renderer)
    assert renderer.calls == []


@respx.mock
def test_browser_result_ignored_when_not_better() -> None:
    url = "https://app.example.com/post/2"
    _serve(url, fixture_text("js_shell.html"))
    renderer = FakeRenderer(fixture_text("js_shell.html"))
    with pytest.raises(NoContentError):
        fetch_url(url, renderer=renderer)
    assert renderer.calls == [url]


@respx.mock
def test_paywalled_teaser_is_flagged() -> None:
    url = "https://news.example.com/storage"
    _serve(url, fixture_text("paywall.html"))
    with pytest.raises(LikelyPaywalledError):
        fetch_url(url, renderer=FakeRenderer(fixture_text("article.html")))


@respx.mock
def test_pdf_link_is_handled_as_pdf() -> None:
    url = "https://example.com/report"
    body = make_pdf([["Storage report page one with enough words to count as real text."] * 3])
    _serve(url, body, headers={"content-type": "application/octet-stream"})
    doc = fetch_url(url, renderer=None)
    assert doc.format == DocFormat.PDF
    assert doc.segments[0].page == 1


@respx.mock
def test_plain_text_response() -> None:
    url = "https://example.com/notes.txt"
    _serve(url, "First para\nwraps.\n\nSecond para.", headers={"content-type": "text/plain"})
    doc = fetch_url(url, renderer=None)
    assert [s.text for s in doc.segments] == ["First para wraps.", "Second para."]


@respx.mock
def test_images_are_unsupported() -> None:
    url = "https://example.com/photo.jpg"
    _serve(url, b"\xff\xd8\xff", headers={"content-type": "image/jpeg"})
    with pytest.raises(UnsupportedContentError):
        fetch_url(url, renderer=None)


@respx.mock
def test_missing_favicon_falls_back_to_site_root() -> None:
    url = "https://blog.example.com/heat-pumps"
    _serve(url, fixture_text("short_post.html"))
    doc = fetch_url(url, renderer=None)
    assert doc.favicon_url == "https://blog.example.com/favicon.ico"
    assert doc.canonical_url == "https://blog.example.com/heat-pumps"


@respx.mock
def test_footer_copyright_is_not_taken_as_publish_date() -> None:
    url = "https://blog.example.com/heat-pumps"
    html = fixture_text("short_post.html").replace(
        "</article>", "</article><footer>Copyright 2026</footer>"
    )
    _serve(url, html)
    assert fetch_url(url, renderer=None).published is None
