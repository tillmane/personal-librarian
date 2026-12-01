import pytest

from app.ingest import from_upload
from app.ingest.errors import InvalidInputError, NoContentError
from app.ingest.pdf import extract_pdf
from app.ingest.types import ArrivalMethod, DocFormat, SegmentKind
from tests.ingest.conftest import make_pdf

PAGE_ONE = [
    "Long-duration energy storage keeps the grid reliable when wind and",
    "solar output drops for days at a time. Iron-air batteries and pumped",
    "hydro are the leading candidates.",
]
PAGE_THREE = [
    "Costs have fallen quickly, but siting and interconnection queues remain",
    "the main bottlenecks for new projects in most markets.",
]


def test_pages_become_segments_with_page_numbers() -> None:
    data = make_pdf([PAGE_ONE, None, PAGE_THREE], title="Storage Outlook")
    segments, title, author = extract_pdf(data)

    assert [s.page for s in segments] == [1, 3]  # blank page 2 is skipped
    assert all(s.kind == SegmentKind.PAGE for s in segments)
    assert title == "Storage Outlook"
    assert author == "Test Author"
    # Hard line wraps are joined into running text.
    assert "when wind and solar output drops" in segments[0].text


def test_hyphenated_line_breaks_are_rejoined() -> None:
    data = make_pdf([["Batteries provide frequency regu-", "lation services to the grid."] * 3])
    segments, _, _ = extract_pdf(data)
    assert "frequency regulation services" in segments[0].text


def test_image_only_pdf_has_no_content() -> None:
    with pytest.raises(NoContentError):
        extract_pdf(make_pdf([None, None]))


def test_corrupt_pdf_is_invalid() -> None:
    with pytest.raises(InvalidInputError):
        extract_pdf(b"%PDF-1.7 this is not really a pdf")


def test_upload_records_arrival_and_positions() -> None:
    doc = from_upload(make_pdf([PAGE_ONE, PAGE_THREE]), "outlook.pdf")
    assert doc.arrival == ArrivalMethod.UPLOAD
    assert doc.format == DocFormat.PDF
    assert doc.source_uri == "upload:outlook.pdf"
    assert doc.segments[1].page == 2
    second = doc.segments[1]
    assert doc.text[second.start_char :].startswith("Costs have fallen")


def test_upload_rejects_non_pdf() -> None:
    with pytest.raises(InvalidInputError):
        from_upload(b"PK\x03\x04 a zip file", "notes.docx")


def test_running_headers_footers_and_page_numbers_are_removed() -> None:
    def body(n: int) -> list[str]:
        return [
            f"Load growth is accelerating in region {chr(64 + n)} this decade.",
            f"Section {chr(64 + n)} covers data centers and new factories.",
            f"Forecast {chr(64 + n)} assumes steady electrification of heating.",
        ]

    pages = [
        ["(c) 2025 Grid Review", str(n), *body(n), f"Page {n} of 5", "Confidential draft"]
        for n in range(1, 6)
    ]
    segments, _, _ = extract_pdf(make_pdf(pages))

    assert len(segments) == 5
    for segment in segments:
        assert "Grid Review" not in segment.text
        assert "Confidential draft" not in segment.text
        assert "Page" not in segment.text
        assert segment.text.startswith("Load growth is accelerating")


def test_lines_repeated_on_few_pages_are_kept() -> None:
    # Two pages aren't enough evidence that a line is a running header.
    pages = [["Shared opening line", "Unique body text number one for this page."] * 3] * 2
    segments, _, _ = extract_pdf(make_pdf(pages))
    assert all("Shared opening line" in s.text for s in segments)
