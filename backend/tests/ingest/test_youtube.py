import json
from dataclasses import dataclass, field
from typing import Any

import httpx
import pytest
import respx
from youtube_transcript_api import NoTranscriptFound, RequestBlocked, TranscriptsDisabled

from app.ingest import fetch_url
from app.ingest.errors import TranscriptUnavailableError
from app.ingest.types import ArrivalMethod, DocFormat, SegmentKind
from app.ingest.youtube import HARD_MAX_WORDS, MAX_SECONDS, merge_snippets

VIDEO = "dQw4w9WgXcQ"
OEMBED = "https://www.youtube.com/oembed"


@dataclass
class Snippet:
    text: str
    start: float
    duration: float = 2.0


@dataclass
class FakeTranscript:
    language_code: str
    is_generated: bool
    snippets: list[Snippet]

    def fetch(self) -> list[Snippet]:
        return self.snippets


@dataclass
class FakeTranscriptList:
    transcripts: list[FakeTranscript] = field(default_factory=list)

    def _find(self, languages: Any, generated: bool) -> FakeTranscript:
        for lang in languages:
            for t in self.transcripts:
                if t.language_code == lang and t.is_generated == generated:
                    return t
        raise NoTranscriptFound(VIDEO, languages, self)

    def find_manually_created_transcript(self, languages: Any) -> FakeTranscript:
        return self._find(languages, generated=False)

    def find_generated_transcript(self, languages: Any) -> FakeTranscript:
        return self._find(languages, generated=True)

    def __iter__(self):  # type: ignore[no-untyped-def]
        return iter(self.transcripts)


class FakeApi:
    def __init__(self, result: FakeTranscriptList | Exception) -> None:
        self.result = result

    def list(self, video_id: str) -> FakeTranscriptList:
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def _snippets(count: int, words: int = 5, step: float = 3.0) -> list[Snippet]:
    return [
        Snippet(" ".join(f"w{i}_{j}" for j in range(words)) + ("." if i % 4 == 3 else ""), i * step)
        for i in range(count)
    ]


def _mock_oembed() -> None:
    respx.get(OEMBED).mock(
        return_value=httpx.Response(
            200,
            content=json.dumps({"title": "Grid Talk", "author_name": "Energy Channel"}).encode(),
            headers={"content-type": "application/json"},
        )
    )


@respx.mock
def test_transcript_becomes_timestamped_segments() -> None:
    _mock_oembed()
    english = FakeTranscript("en", False, _snippets(60))
    api = FakeApi(FakeTranscriptList([english]))

    doc = fetch_url(f"https://youtu.be/{VIDEO}?si=x", transcript_api=api)

    assert doc.format == DocFormat.AUDIO_TRANSCRIPT
    assert doc.arrival == ArrivalMethod.PUBLIC_FETCH
    assert doc.canonical_url == f"https://www.youtube.com/watch?v={VIDEO}"
    assert doc.title == "Grid Talk"
    assert doc.author == "Energy Channel"
    assert doc.site_name == "YouTube"
    assert doc.language == "en"
    assert len(doc.segments) > 1
    assert all(s.kind == SegmentKind.CAPTION for s in doc.segments)
    assert doc.segments[0].start_seconds == 0.0
    starts = [s.start_seconds for s in doc.segments]
    assert starts == sorted(starts)
    assert doc.word_count == 300


@respx.mock
def test_manual_english_preferred_over_generated() -> None:
    _mock_oembed()
    generated = FakeTranscript("en", True, [Snippet("auto captions here", 0)])
    manual = FakeTranscript("en", False, [Snippet("manual captions here", 0)])
    api = FakeApi(FakeTranscriptList([generated, manual]))
    doc = fetch_url(f"https://www.youtube.com/watch?v={VIDEO}", transcript_api=api)
    assert doc.text == "manual captions here"


@respx.mock
def test_falls_back_to_other_language_manual_first() -> None:
    _mock_oembed()
    auto_de = FakeTranscript("de", True, [Snippet("automatisch", 0)])
    manual_fr = FakeTranscript("fr", False, [Snippet("bonjour le réseau", 0)])
    api = FakeApi(FakeTranscriptList([auto_de, manual_fr]))
    doc = fetch_url(f"https://www.youtube.com/watch?v={VIDEO}", transcript_api=api)
    assert doc.language == "fr"
    assert doc.text == "bonjour le réseau"


@respx.mock
def test_oembed_failure_is_not_fatal() -> None:
    respx.get(OEMBED).mock(return_value=httpx.Response(404))
    api = FakeApi(FakeTranscriptList([FakeTranscript("en", False, _snippets(4))]))
    doc = fetch_url(f"https://www.youtube.com/watch?v={VIDEO}", transcript_api=api)
    assert doc.title is None


@pytest.mark.parametrize(
    "error",
    [TranscriptsDisabled(VIDEO), RequestBlocked(VIDEO)],
)
def test_unavailable_transcripts_raise(error: Exception) -> None:
    with pytest.raises(TranscriptUnavailableError):
        fetch_url(f"https://www.youtube.com/watch?v={VIDEO}", transcript_api=FakeApi(error))


def test_no_transcripts_at_all() -> None:
    with pytest.raises(TranscriptUnavailableError):
        fetch_url(
            f"https://www.youtube.com/watch?v={VIDEO}",
            transcript_api=FakeApi(FakeTranscriptList([])),
        )


def test_merge_drops_sound_tags_and_speaker_marks() -> None:
    segments = merge_snippets(
        [
            ("[Music]", 0.0, 2.0),
            (">> Welcome back.", 2.0, 2.0),
            ("[Applause] Thanks ♪", 4.0, 2.0),
            ("[♪♪♪]", 6.0, 2.0),
        ]
    )
    assert [s.text for s in segments] == ["Welcome back. Thanks"]
    assert segments[0].start_seconds == 2.0


def test_merge_respects_word_and_time_limits() -> None:
    # No sentence ends, so only the hard word cap splits.
    long_run = [(" ".join(["word"] * 10), float(i), 1.0) for i in range(40)]
    segments = merge_snippets(long_run)
    assert all(len(s.text.split()) <= HARD_MAX_WORDS for s in segments)
    assert sum(len(s.text.split()) for s in segments) == 400

    # A long silence starts a new segment even when the word count is low.
    gap = [("first part", 0.0, 1.0), ("after a long pause", MAX_SECONDS + 10, 1.0)]
    assert [s.start_seconds for s in merge_snippets(gap)] == [0.0, MAX_SECONDS + 10]
