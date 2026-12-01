import pytest

from app.ingest.errors import InvalidInputError
from app.ingest.urls import canonicalize, is_url, youtube_video_id

VIDEO = "dQw4w9WgXcQ"


@pytest.mark.parametrize(
    "url",
    [
        f"https://www.youtube.com/watch?v={VIDEO}",
        f"https://youtube.com/watch?v={VIDEO}&t=42s&list=PL123",
        f"https://m.youtube.com/watch?feature=share&v={VIDEO}",
        f"https://youtu.be/{VIDEO}?si=abc123",
        f"https://www.youtube.com/shorts/{VIDEO}",
        f"https://www.youtube.com/embed/{VIDEO}",
        f"https://www.youtube.com/live/{VIDEO}?feature=shared",
    ],
)
def test_youtube_forms_resolve_to_one_watch_url(url: str) -> None:
    assert youtube_video_id(url) == VIDEO
    assert canonicalize(url) == f"https://www.youtube.com/watch?v={VIDEO}"


@pytest.mark.parametrize(
    "url",
    [
        "https://www.youtube.com/@somechannel",
        "https://www.youtube.com/watch?v=short",
        "https://notyoutube.com/watch?v=dQw4w9WgXcQ",
        "https://example.com/youtu.be/dQw4w9WgXcQ",
    ],
)
def test_non_video_links_are_not_youtube(url: str) -> None:
    assert youtube_video_id(url) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("HTTPS://Example.COM/Path/", "https://example.com/Path"),
        ("https://example.com:443/a#section-2", "https://example.com/a"),
        ("http://example.com:80/", "http://example.com/"),
        ("https://example.com:8443/a", "https://example.com:8443/a"),
        (
            "https://example.com/a?utm_source=x&id=7&fbclid=abc&UTM_Medium=y&gclid=z",
            "https://example.com/a?id=7",
        ),
        ("https://example.com", "https://example.com/"),
        ("  https://example.com/a?q=1&q=2  ", "https://example.com/a?q=1&q=2"),
    ],
)
def test_canonicalize(raw: str, expected: str) -> None:
    assert canonicalize(raw) == expected


@pytest.mark.parametrize(
    "raw", ["ftp://example.com/file", "file:///etc/passwd", "example.com", "just some text", ""]
)
def test_non_http_inputs_are_rejected(raw: str) -> None:
    assert not is_url(raw)
    with pytest.raises(InvalidInputError):
        canonicalize(raw)
