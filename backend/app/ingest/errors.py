"""Fetch errors. Each maps to a user-facing reason in Phase 2's job status."""


class FetchError(Exception):
    """Base class for anything that stops an item from being fetched or cleaned."""


class InvalidInputError(FetchError):
    """The input isn't a usable URL, file, or text."""


class BlockedUrlError(FetchError):
    """The URL points at a non-public address or uses a disallowed scheme (SSRF guard)."""


class TooLargeError(FetchError):
    """The response exceeded the configured size cap."""


class HttpStatusError(FetchError):
    def __init__(self, status_code: int, url: str) -> None:
        super().__init__(f"HTTP {status_code} for {url}")
        self.status_code = status_code
        self.url = url


class LikelyPaywalledError(FetchError):
    """Access was refused or only a teaser came back. Candidate for extension capture."""


class NoContentError(FetchError):
    """No usable text was found (empty page, image-only PDF, and so on)."""


class TranscriptUnavailableError(FetchError):
    """The YouTube video has no transcript we can fetch."""


class UnsupportedContentError(FetchError):
    """The response is a content type we don't ingest (images, video files, and so on)."""
