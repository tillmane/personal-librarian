"""Text normalization, assembly, and fingerprinting.

Every fetcher produces raw segments; `build_document_text` normalizes them, joins them
with blank lines, and records each segment's `start_char` in the final text. The
fingerprint is the SHA-256 of that final text, so two copies that differ only in
whitespace or Unicode form get the same fingerprint.
"""

import hashlib
import re
import unicodedata

from app.ingest.types import Segment

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f​‌‍⁠﻿]")
_MANY_NEWLINES = re.compile(r"\n{3,}")
_SOFT_HYPHEN = "­"

SEGMENT_SEPARATOR = "\n\n"


def normalize_text(text: str, *, keep_newlines: bool = False) -> str:
    """NFC-normalize, strip control and zero-width characters, collapse whitespace.

    With keep_newlines (for code), line breaks and indentation survive; only trailing
    spaces and runs of blank lines are trimmed. Otherwise all whitespace collapses to
    single spaces.
    """
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace(_SOFT_HYPHEN, "")
    text = _CONTROL.sub("", text)
    if keep_newlines:
        lines = [line.replace("\t", "    ").rstrip() for line in text.split("\n")]
        text = _MANY_NEWLINES.sub("\n\n", "\n".join(lines))
        return text.strip("\n")
    return " ".join(text.split())


def build_document_text(segments: list[Segment]) -> tuple[str, list[Segment]]:
    """Join segments into one text and return it with offset-stamped segments.

    Empty segments are dropped. Segment text is assumed to be normalized already.
    """
    parts: list[str] = []
    placed: list[Segment] = []
    offset = 0
    for segment in segments:
        if not segment.text:
            continue
        if parts:
            offset += len(SEGMENT_SEPARATOR)
        placed.append(segment.model_copy(update={"start_char": offset}))
        parts.append(segment.text)
        offset += len(segment.text)
    return SEGMENT_SEPARATOR.join(parts), placed


def fingerprint(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def word_count(text: str) -> int:
    return len(text.split())
