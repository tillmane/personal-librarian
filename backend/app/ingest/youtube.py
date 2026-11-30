"""YouTube transcripts with timestamps (decision 0006).

Caption snippets are a few words each, so they're merged into paragraph-sized segments
that keep the start time of their first snippet. Title and channel come from YouTube's
public oEmbed endpoint, which needs no API key.

Known limit: YouTube often blocks transcript requests from cloud and datacenter IPs.
"""

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlencode

import httpx
from youtube_transcript_api import (
    CouldNotRetrieveTranscript,
    IpBlocked,
    NoTranscriptFound,
    RequestBlocked,
    YouTubeTranscriptApi,
)

from app.ingest.clean import normalize_text
from app.ingest.errors import FetchError, TranscriptUnavailableError
from app.ingest.safety import get_throttle, safe_get
from app.ingest.types import Segment, SegmentKind
from app.ingest.urls import youtube_watch_url

log = logging.getLogger(__name__)

PREFERRED_LANGUAGES = ("en", "en-US", "en-GB")
# Merge caption snippets until a segment reaches about this many words, ending at a
# sentence boundary when one comes soon after, and never spanning more than MAX_SECONDS.
TARGET_WORDS = 80
HARD_MAX_WORDS = 140
MAX_SECONDS = 90.0

# Bracketed annotations such as [Music], [Applause], [crosstalk], [♪♪♪], plus bare ♪ marks.
_SOUND_TAG = re.compile(r"\[[^\]]{0,40}\]|[♪♫]")
_SPEAKER_MARK = re.compile(r"^\s*>>\s*")
_SENTENCE_END = re.compile(r"[.!?][\"')\]]?$")


class TranscriptApi(Protocol):
    def list(self, video_id: str) -> Any: ...


@dataclass
class YouTubeResult:
    segments: list[Segment]
    title: str | None
    channel: str | None
    language: str | None


def fetch_youtube(
    video_id: str,
    *,
    transcript_api: TranscriptApi | None = None,
    client: httpx.Client | None = None,
) -> YouTubeResult:
    api = transcript_api or YouTubeTranscriptApi()
    get_throttle().wait("www.youtube.com")
    try:
        transcripts = api.list(video_id)
        transcript = _choose_transcript(transcripts)
        fetched = transcript.fetch()
    except (IpBlocked, RequestBlocked) as exc:
        raise TranscriptUnavailableError(
            "YouTube blocked the transcript request from this network"
        ) from exc
    except CouldNotRetrieveTranscript as exc:
        reason = type(exc).__name__
        raise TranscriptUnavailableError(f"No transcript for video {video_id} ({reason})") from exc

    segments = merge_snippets(
        (snippet.text, float(snippet.start), float(snippet.duration)) for snippet in fetched
    )
    if not segments:
        raise TranscriptUnavailableError(f"The transcript for video {video_id} is empty")

    title, channel = _oembed(video_id, client)
    language = getattr(transcript, "language_code", None)
    return YouTubeResult(segments=segments, title=title, channel=channel, language=language)


def _choose_transcript(transcripts: Any) -> Any:
    """English manual captions, then English auto-generated, then anything else
    (manual before generated)."""
    for finder in ("find_manually_created_transcript", "find_generated_transcript"):
        try:
            return getattr(transcripts, finder)(PREFERRED_LANGUAGES)
        except NoTranscriptFound:
            continue
    available = sorted(transcripts, key=lambda t: bool(getattr(t, "is_generated", False)))
    if not available:
        raise TranscriptUnavailableError("The video has no transcripts")
    return available[0]


def merge_snippets(snippets: Any) -> list[Segment]:
    """Merge (text, start, duration) caption snippets into paragraph-sized segments."""
    segments: list[Segment] = []
    words: list[str] = []
    start: float | None = None

    def flush() -> None:
        nonlocal words, start
        if words and start is not None:
            text = normalize_text(" ".join(words))
            if text:
                segments.append(
                    Segment(kind=SegmentKind.CAPTION, text=text, start_seconds=round(start, 2))
                )
        words, start = [], None

    for raw_text, snippet_start, _duration in snippets:
        text = normalize_text(_SPEAKER_MARK.sub("", _SOUND_TAG.sub(" ", raw_text or "")))
        if not text:
            continue
        if start is not None and snippet_start - start > MAX_SECONDS:
            flush()
        if start is None:
            start = snippet_start
        words.extend(text.split())
        if len(words) >= HARD_MAX_WORDS or (
            len(words) >= TARGET_WORDS and _SENTENCE_END.search(text)
        ):
            flush()
    flush()
    return segments


def _oembed(video_id: str, client: httpx.Client | None) -> tuple[str | None, str | None]:
    query = urlencode({"url": youtube_watch_url(video_id), "format": "json"})
    try:
        response = safe_get(
            f"https://www.youtube.com/oembed?{query}", max_bytes=256 * 1024, client=client
        )
        data = json.loads(response.body)
    except (FetchError, ValueError):
        log.info("oembed lookup failed for %s", video_id, exc_info=True)
        return None, None
    title = normalize_text(str(data.get("title") or "")) or None
    channel = normalize_text(str(data.get("author_name") or "")) or None
    return title, channel
