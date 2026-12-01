"""Headless-browser fallback for pages that build their content with JavaScript.

Chromium is installed only in the worker image (decision 0016). Playwright is imported
lazily, so the API process never loads it, and a missing browser raises
RendererUnavailableError, which callers treat as "no fallback available".

Every request the page makes goes through the SSRF guard. Images, media, and fonts are
skipped; they aren't needed for text.
"""

import logging
from typing import Protocol

from app.config import get_settings
from app.ingest.errors import BlockedUrlError, FetchError, TooLargeError
from app.ingest.safety import check_url

log = logging.getLogger(__name__)

_SKIPPED_RESOURCES = {"image", "media", "font"}


class RendererUnavailableError(Exception):
    """The browser isn't installed or couldn't start."""


class Renderer(Protocol):
    def render(self, url: str) -> str:
        """Load the URL in a browser and return the rendered HTML."""
        ...


class PlaywrightRenderer:
    def render(self, url: str) -> str:
        settings = get_settings()
        check_url(url)
        try:
            from playwright.sync_api import Error as PlaywrightError
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise RendererUnavailableError("playwright isn't installed") from exc

        timeout_ms = int(settings.browser_timeout_seconds * 1000)
        try:
            with sync_playwright() as p:
                try:
                    browser = p.chromium.launch(headless=True)
                except PlaywrightError as exc:
                    raise RendererUnavailableError(f"Chromium couldn't start: {exc}") from exc
                try:
                    context = browser.new_context(
                        user_agent=settings.fetch_user_agent,
                        accept_downloads=False,
                        service_workers="block",
                    )
                    page = context.new_page()
                    page.route("**/*", _guard_route)
                    page.goto(url, wait_until="networkidle", timeout=timeout_ms)
                    check_url(page.url)  # the final URL after any redirects
                    html = page.content()
                finally:
                    browser.close()
        except (FetchError, RendererUnavailableError):
            raise
        except PlaywrightError as exc:
            raise FetchError(f"Browser render failed for {url}: {exc}") from exc

        if len(html.encode("utf-8")) > settings.fetch_max_html_bytes:
            raise TooLargeError(f"Rendered page at {url} exceeded the HTML size limit")
        return html


def _guard_route(route) -> None:  # type: ignore[no-untyped-def]
    request = route.request
    if request.resource_type in _SKIPPED_RESOURCES:
        route.abort()
        return
    if request.url.startswith(("data:", "blob:")):
        route.continue_()
        return
    try:
        check_url(request.url)
    except BlockedUrlError:
        log.warning("browser blocked request to %s", request.url)
        route.abort("blockedbyclient")
        return
    route.continue_()


_default: Renderer | None = None


def default_renderer() -> Renderer:
    global _default
    if _default is None:
        _default = PlaywrightRenderer()
    return _default
