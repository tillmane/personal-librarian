from app.ingest.clean import build_document_text, fingerprint, normalize_text, word_count
from app.ingest.types import Segment, SegmentKind


def test_normalize_collapses_whitespace_and_strips_invisible_characters() -> None:
    raw = "  Grid  stability\t\n is​  key\x07.﻿ "
    assert normalize_text(raw) == "Grid stability is key."


def test_normalize_uses_nfc_and_drops_soft_hyphens() -> None:
    decomposed = "Café elec­tricity"
    assert normalize_text(decomposed) == "Café electricity"


def test_keep_newlines_preserves_code_indentation() -> None:
    raw = "def f():\r\n\treturn 1   \n\n\n\nprint(f())\n"
    assert normalize_text(raw, keep_newlines=True) == "def f():\n    return 1\n\nprint(f())"


def test_build_document_text_records_offsets() -> None:
    segments = [
        Segment(kind=SegmentKind.HEADING, text="Title", level=1),
        Segment(kind=SegmentKind.PARAGRAPH, text=""),  # dropped
        Segment(kind=SegmentKind.PARAGRAPH, text="First paragraph."),
        Segment(kind=SegmentKind.PARAGRAPH, text="Second."),
    ]
    text, placed = build_document_text(segments)
    assert text == "Title\n\nFirst paragraph.\n\nSecond."
    assert len(placed) == 3
    for segment in placed:
        assert text[segment.start_char : segment.start_char + len(segment.text)] == segment.text


def test_fingerprint_ignores_whitespace_and_unicode_form_differences() -> None:
    a = [Segment(kind=SegmentKind.PARAGRAPH, text=normalize_text("Café   au lait\n"))]
    b = [Segment(kind=SegmentKind.PARAGRAPH, text=normalize_text(" Café au\tlait"))]
    assert fingerprint(build_document_text(a)[0]) == fingerprint(build_document_text(b)[0])


def test_fingerprint_changes_with_content() -> None:
    assert fingerprint("one") != fingerprint("two")
    assert len(fingerprint("one")) == 64


def test_word_count() -> None:
    assert word_count("one two\n\nthree") == 3
