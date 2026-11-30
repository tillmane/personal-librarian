"""URL classification and canonicalization.

The canonical URL plus the text fingerprint is how duplicates are detected (spec
Appendix A), so two links to the same page should canonicalize to the same string.
"""

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.ingest.errors import InvalidInputError

# Query parameters that only track the click, never change the content.
_TRACKING_PARAMS = {
    "fbclid",
    "gclid",
    "dclid",
    "gbraid",
    "wbraid",
    "msclkid",
    "mc_cid",
    "mc_eid",
    "igshid",
    "yclid",
    "_hsenc",
    "_hsmi",
    "mkt_tok",
    "ref_src",
    "si",
}
_TRACKING_PREFIXES = ("utm_",)

_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
_YOUTUBE_SHORT_HOSTS = {"youtu.be", "www.youtu.be"}
_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def parse_http_url(raw: str) -> str:
    """Return the trimmed URL if it's an absolute http(s) URL with a host, else raise."""
    url = raw.strip()
    try:
        parts = urlsplit(url)
    except ValueError as exc:
        raise InvalidInputError(f"Not a valid URL: {raw!r}") from exc
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise InvalidInputError(f"Only http and https URLs are supported: {raw!r}")
    return url


def is_url(raw: str) -> bool:
    try:
        parse_http_url(raw)
    except InvalidInputError:
        return False
    return True


def youtube_video_id(url: str) -> str | None:
    """Return the 11-character video ID for any common YouTube link form, else None."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    candidate: str | None = None
    if host in _YOUTUBE_SHORT_HOSTS:
        candidate = parts.path.lstrip("/").split("/")[0]
    elif host in _YOUTUBE_HOSTS:
        segments = [s for s in parts.path.split("/") if s]
        if segments[:1] == ["watch"]:
            candidate = dict(parse_qsl(parts.query)).get("v")
        elif len(segments) >= 2 and segments[0] in ("shorts", "embed", "live", "v"):
            candidate = segments[1]
    if candidate and _VIDEO_ID.match(candidate):
        return candidate
    return None


def youtube_watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def canonicalize(url: str) -> str:
    """Normalize a URL so equivalent links compare equal.

    Lowercases scheme and host, drops the fragment, default ports, tracking
    parameters, and a trailing slash on non-root paths. YouTube links become
    the standard watch URL.
    """
    url = parse_http_url(url)
    video_id = youtube_video_id(url)
    if video_id:
        return youtube_watch_url(video_id)

    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower().rstrip(".")
    port = parts.port
    netloc = host
    if port and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        netloc = f"{host}:{port}"

    path = parts.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")

    query_pairs = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if k.lower() not in _TRACKING_PARAMS and not k.lower().startswith(_TRACKING_PREFIXES)
    ]
    query = urlencode(query_pairs, doseq=True)
    return urlunsplit((scheme, netloc, path, query, ""))
