"""Shared fixtures for fetch-and-clean tests. Everything here is offline."""

import io
from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app.ingest import safety

FIXTURES = Path(__file__).parent.parent / "fixtures" / "ingest"
PUBLIC_IP = "93.184.215.14"

# Hostnames the fake resolver sends to non-public addresses.
PRIVATE_HOSTS = {
    "intranet.example.com": ["10.0.0.5"],
    "rebind.example.com": [PUBLIC_IP, "127.0.0.1"],
    "metadata.example.com": ["169.254.169.254"],
}


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    """No real DNS lookups in tests: every host resolves to a public IP unless listed."""
    monkeypatch.setattr(safety, "resolve_host", lambda host: PRIVATE_HOSTS.get(host, [PUBLIC_IP]))


@pytest.fixture(autouse=True)
def no_throttle(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(safety, "_throttle", safety.HostThrottle(0))


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(pages: list[list[str] | None], *, title: str | None = None) -> bytes:
    """Build a PDF in memory. Each page is a list of text lines, or None for a blank
    (image-only stand-in) page."""
    writer = PdfWriter()
    font = writer._add_object(
        DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
    )
    for lines in pages:
        page = writer.add_blank_page(612, 792)
        if not lines:
            continue
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        ops = ["BT", "/F1 11 Tf", "14 TL", "72 720 Td"]
        for line in lines:
            ops.append(f"({_escape(line)}) Tj T*" if line else "T*")
        ops.append("ET")
        stream = DecodedStreamObject()
        stream.set_data("\n".join(ops).encode("latin-1"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    if title:
        writer.add_metadata({"/Title": title, "/Author": "Test Author"})
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


class FakeRenderer:
    """Stands in for Playwright. Returns fixed HTML and records the URLs it rendered."""

    def __init__(self, html: str) -> None:
        self.html = html
        self.calls: list[str] = []

    def render(self, url: str) -> str:
        self.calls.append(url)
        return self.html
