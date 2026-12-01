import httpx
import pytest
import respx

from app.ingest.errors import (
    BlockedUrlError,
    HttpStatusError,
    LikelyPaywalledError,
    TooLargeError,
)
from app.ingest.safety import HostThrottle, check_url, is_public_ip, safe_get


@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.1.2.3",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",
        "100.64.0.1",
        "0.0.0.0",  # noqa: S104 (testing that it is blocked)
        "224.0.0.1",
        "::1",
        "fd00::1",
        "fe80::1",
        "::ffff:127.0.0.1",
    ],
)
def test_non_public_ips(ip: str) -> None:
    assert not is_public_ip(ip)


@pytest.mark.parametrize("ip", ["93.184.215.14", "8.8.8.8", "2606:4700::1111"])
def test_public_ips(ip: str) -> None:
    assert is_public_ip(ip)


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/admin",
        "http://[::1]:8000/",
        "http://localhost:5432/",
        "http://api.localhost/",
        "http://intranet.example.com/",  # resolves to 10.0.0.5
        "http://metadata.example.com/latest/meta-data/",  # resolves to 169.254.169.254
        "http://rebind.example.com/",  # one public and one loopback address
        "file:///etc/passwd",
        "gopher://example.com/",
    ],
)
def test_check_url_blocks_non_public_targets(url: str) -> None:
    with pytest.raises(BlockedUrlError):
        check_url(url)


def test_check_url_allows_public_host() -> None:
    assert check_url("https://example.com/a") == "https://example.com/a"


@respx.mock
def test_redirect_to_private_address_is_blocked() -> None:
    route = respx.get("https://example.com/start").mock(
        return_value=httpx.Response(302, headers={"location": "http://intranet.example.com/x"})
    )
    private = respx.get("http://intranet.example.com/x")
    with pytest.raises(BlockedUrlError):
        safe_get("https://example.com/start", max_bytes=1000)
    assert route.called
    assert not private.called


@respx.mock
def test_relative_redirect_is_followed_and_final_url_reported() -> None:
    respx.get("https://example.com/old").mock(
        return_value=httpx.Response(301, headers={"location": "/new"})
    )
    respx.get("https://example.com/new").mock(
        return_value=httpx.Response(
            200, content=b"<p>hi</p>", headers={"content-type": "text/html; charset=UTF-8"}
        )
    )
    result = safe_get("https://example.com/old", max_bytes=1000)
    assert result.url == "https://example.com/new"
    assert result.content_type == "text/html"
    assert result.charset == "utf-8"
    assert result.body == b"<p>hi</p>"


@respx.mock
def test_redirect_loop_stops() -> None:
    respx.get("https://example.com/loop").mock(
        return_value=httpx.Response(302, headers={"location": "/loop"})
    )
    with pytest.raises(HttpStatusError):
        safe_get("https://example.com/loop", max_bytes=1000)


@respx.mock
def test_declared_size_over_cap_is_refused() -> None:
    respx.get("https://example.com/big").mock(return_value=httpx.Response(200, content=b"x" * 5000))
    with pytest.raises(TooLargeError):
        safe_get("https://example.com/big", max_bytes=1000)


@respx.mock
def test_streamed_size_over_cap_is_cut_off() -> None:
    # An iterator body has no Content-Length, so the cap is enforced while streaming.
    respx.get("https://example.com/stream").mock(
        return_value=httpx.Response(200, content=iter([b"x" * 600, b"x" * 600]))
    )
    with pytest.raises(TooLargeError):
        safe_get("https://example.com/stream", max_bytes=1000)


@respx.mock
def test_cap_can_depend_on_content_type() -> None:
    respx.get("https://example.com/doc.pdf").mock(
        return_value=httpx.Response(
            200, content=b"%PDF-" + b"x" * 3000, headers={"content-type": "application/pdf"}
        )
    )
    result = safe_get(
        "https://example.com/doc.pdf",
        max_bytes=1000,
        max_bytes_for_type=lambda ct: 10_000 if ct == "application/pdf" else 1000,
    )
    assert len(result.body) == 3005


@pytest.mark.parametrize("status", [401, 402, 403])
@respx.mock
def test_access_refused_is_likely_paywalled(status: int) -> None:
    respx.get("https://example.com/a").mock(return_value=httpx.Response(status))
    with pytest.raises(LikelyPaywalledError):
        safe_get("https://example.com/a", max_bytes=1000)


@pytest.mark.parametrize("status", [404, 410, 500, 503])
@respx.mock
def test_other_errors_carry_status(status: int) -> None:
    respx.get("https://example.com/a").mock(return_value=httpx.Response(status))
    with pytest.raises(HttpStatusError) as info:
        safe_get("https://example.com/a", max_bytes=1000)
    assert info.value.status_code == status


@respx.mock
def test_timeout_becomes_http_status_error() -> None:
    respx.get("https://example.com/slow").mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(HttpStatusError) as info:
        safe_get("https://example.com/slow", max_bytes=1000)
    assert info.value.status_code == 504


@respx.mock
def test_user_agent_is_sent() -> None:
    route = respx.get("https://example.com/").mock(return_value=httpx.Response(200, content=b""))
    safe_get("https://example.com/", max_bytes=1000)
    assert "PersonalLibrarian" in route.calls.last.request.headers["user-agent"]


def test_host_throttle_spaces_requests_per_host() -> None:
    now = [100.0]
    slept: list[float] = []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        now[0] += seconds

    throttle = HostThrottle(1.0, clock=lambda: now[0], sleep=sleep)
    throttle.wait("a.example")
    throttle.wait("b.example")  # different host: no wait
    throttle.wait("a.example")  # same host immediately: waits the full interval
    now[0] += 5
    throttle.wait("a.example")  # long after: no wait
    assert slept == [1.0]
