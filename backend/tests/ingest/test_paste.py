import pytest

from app.ingest import fetch_url, from_paste
from app.ingest.errors import BlockedUrlError, InvalidInputError, NoContentError
from app.ingest.types import ArrivalMethod, DocFormat, SegmentKind

MARKDOWN = """# Heat pump notes

Cold-climate models hold capacity
below freezing.

## Sizing

- Do a Manual J load calculation.
- Don't oversize.

```
cop = heat_out / electricity_in
    # indented comment
```
"""


def test_paste_parses_markdown_structure() -> None:
    doc = from_paste(MARKDOWN)
    assert doc.arrival == ArrivalMethod.PASTE
    assert doc.format == DocFormat.MARKDOWN
    assert doc.source_uri == "paste"
    assert doc.title == "Heat pump notes"
    assert [(s.kind, s.text) for s in doc.segments] == [
        (SegmentKind.HEADING, "Heat pump notes"),
        (SegmentKind.PARAGRAPH, "Cold-climate models hold capacity below freezing."),
        (SegmentKind.HEADING, "Sizing"),
        (SegmentKind.LIST_ITEM, "Do a Manual J load calculation."),
        (SegmentKind.LIST_ITEM, "Don't oversize."),
        (SegmentKind.CODE, "cop = heat_out / electricity_in\n    # indented comment"),
    ]
    assert [s.level for s in doc.segments if s.kind == SegmentKind.HEADING] == [1, 2]


def test_paste_plain_transcript_with_explicit_title() -> None:
    doc = from_paste("Speaker one talks.\n\nSpeaker two replies.", title="  Panel  ")
    assert doc.title == "Panel"
    assert len(doc.segments) == 2


def test_empty_paste_has_no_content() -> None:
    with pytest.raises(NoContentError):
        from_paste("   \n\n  ")


def test_fetch_url_rejects_non_urls_and_private_targets() -> None:
    with pytest.raises(InvalidInputError):
        fetch_url("not a url")
    with pytest.raises(BlockedUrlError):
        fetch_url("http://169.254.169.254/latest/meta-data/", renderer=None)
