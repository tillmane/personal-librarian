"""Safe outbound HTTP for user-supplied URLs (spec §6).

The backend fetches whatever URL a user pastes, so every request goes through here:

- SSRF guard: http/https only, and the host must resolve only to public IPs. Redirects
  are followed by hand so every hop is checked.
- Size caps, streamed, so a huge response is cut off rather than buffered.
- Timeouts and a custom User-Agent.
- A per-host minimum interval, so bulk work doesn't hammer one site.

Residual risk: DNS can change between the check and the connect (DNS rebinding). That
needs IP pinning at the transport level, which is worth adding before other users are
admitted (Stage 2).
"""

import ipaddress
import socket
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import httpx

from app.config import get_settings
from app.ingest.errors import (
    BlockedUrlError,
    HttpStatusError,
    LikelyPaywalledError,
    TooLargeError,
)
from app.ingest.urls import parse_http_url

_REDIRECT_CODES = {301, 302, 303, 307, 308}
_PAYWALL_CODES = {401, 402, 403}


def resolve_host(host: str) -> list[str]:
    """Return every IP the host resolves to. Tests replace this."""
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise BlockedUrlError(f"Could not resolve host {host!r}") from exc
    return sorted({str(info[4][0]) for info in infos})


def is_public_ip(value: str) -> bool:
    ip = ipaddress.ip_address(value.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def check_url(url: str) -> str:
    """Raise BlockedUrlError unless the URL is http(s) and its host is public."""
    try:
        url = parse_http_url(url)
    except Exception as exc:
        raise BlockedUrlError(str(exc)) from exc
    host = urlsplit(url).hostname or ""
    try:
        addresses = [str(ipaddress.ip_address(host))]
    except ValueError:
        if host.lower() == "localhost" or host.lower().endswith(".localhost"):
            raise BlockedUrlError(f"Blocked non-public host {host!r}") from None
        addresses = resolve_host(host)
    if not addresses:
        raise BlockedUrlError(f"Host {host!r} has no addresses")
    for address in addresses:
        if not is_public_ip(address):
            raise BlockedUrlError(f"Blocked non-public address {address} for host {host!r}")
    return url


class HostThrottle:
    """Keeps at least `interval` seconds between requests to the same host, per process."""

    def __init__(
        self,
        interval: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.interval = interval
        self._clock = clock
        self._sleep = sleep
        self._next_allowed: dict[str, float] = {}
        self._lock = threading.Lock()

    def wait(self, host: str) -> None:
        if self.interval <= 0:
            return
        with self._lock:
            now = self._clock()
            start = max(now, self._next_allowed.get(host, now))
            self._next_allowed[host] = start + self.interval
        delay = start - now
        if delay > 0:
            self._sleep(delay)


_throttle: HostThrottle | None = None


def get_throttle() -> HostThrottle:
    global _throttle
    if _throttle is None:
        _throttle = HostThrottle(get_settings().fetch_min_host_interval_seconds)
    return _throttle


@dataclass(frozen=True)
class FetchedResponse:
    url: str  # final URL after redirects
    status_code: int
    content_type: str  # lowercased media type, no parameters
    charset: str | None
    body: bytes


def build_client() -> httpx.Client:
    settings = get_settings()
    timeout = httpx.Timeout(
        settings.fetch_read_timeout_seconds, connect=settings.fetch_connect_timeout_seconds
    )
    return httpx.Client(
        timeout=timeout,
        follow_redirects=False,
        headers={
            "User-Agent": settings.fetch_user_agent,
            "Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.5",
            "Accept-Language": "en;q=1.0, *;q=0.5",
        },
    )


def safe_get(
    url: str,
    *,
    max_bytes: int,
    client: httpx.Client | None = None,
    max_bytes_for_type: Callable[[str], int] | None = None,
) -> FetchedResponse:
    """GET a public URL with redirect checks, a size cap, and host throttling.

    `max_bytes_for_type` can raise the cap once the content type is known (PDFs are
    allowed to be bigger than HTML). 401, 402, and 403 raise LikelyPaywalledError;
    other 4xx/5xx raise HttpStatusError.
    """
    settings = get_settings()
    owns_client = client is None
    client = client or build_client()
    try:
        current = url
        for _ in range(settings.fetch_max_redirects + 1):
            current = check_url(current)
            get_throttle().wait(urlsplit(current).hostname or "")
            with client.stream("GET", current) as response:
                if response.status_code in _REDIRECT_CODES:
                    location = response.headers.get("location")
                    if not location:
                        raise HttpStatusError(response.status_code, current)
                    current = urljoin(current, location)
                    continue
                if response.status_code in _PAYWALL_CODES:
                    raise LikelyPaywalledError(
                        f"HTTP {response.status_code} for {current}: access refused (paywall, "
                        "login, or bot blocking). Capture it with the extension or upload a copy."
                    )
                if response.status_code >= 400:
                    raise HttpStatusError(response.status_code, current)

                content_type, charset = _parse_content_type(response.headers.get("content-type"))
                limit = max_bytes_for_type(content_type) if max_bytes_for_type else max_bytes
                declared = response.headers.get("content-length")
                if declared and declared.isdigit() and int(declared) > limit:
                    raise TooLargeError(f"{current} is {declared} bytes; limit is {limit}")
                chunks: list[bytes] = []
                total = 0
                for chunk in response.iter_bytes():
                    total += len(chunk)
                    if total > limit:
                        raise TooLargeError(f"{current} exceeded the {limit}-byte limit")
                    chunks.append(chunk)
                return FetchedResponse(
                    url=current,
                    status_code=response.status_code,
                    content_type=content_type,
                    charset=charset,
                    body=b"".join(chunks),
                )
        raise HttpStatusError(310, f"{url} (more than {settings.fetch_max_redirects} redirects)")
    except httpx.TimeoutException as exc:
        raise HttpStatusError(504, f"{url} (timed out)") from exc
    except httpx.TransportError as exc:
        raise HttpStatusError(502, f"{url} ({type(exc).__name__})") from exc
    finally:
        if owns_client:
            client.close()


def _parse_content_type(header: str | None) -> tuple[str, str | None]:
    if not header:
        return "", None
    media_type, _, params = header.partition(";")
    charset = None
    for param in params.split(";"):
        key, _, value = param.strip().partition("=")
        if key.lower() == "charset" and value:
            charset = value.strip("\"'").lower()
    return media_type.strip().lower(), charset
