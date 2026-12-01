import json
from pathlib import Path
from typing import Any

import pytest

from app.config import Settings
from app.ingest import from_paste
from app.ingest.types import CleanDocument

FIXTURES = Path(__file__).parent.parent / "fixtures"

CATEGORIES = ["Energy & Grid", "Economics", "Other"]

VPP_TEXT = """# How Virtual Power Plants Keep the Grid Stable

A virtual power plant (VPP) aggregates home batteries, rooftop solar inverters, smart
thermostats, and electric vehicle chargers, and dispatches them as a single power station.

## Frequency regulation

Grids in North America hold sixty hertz. Batteries respond in milliseconds, while gas
peaker plants take minutes. Demand response shifts flexible load such as water heaters.
"""


def payload(**overrides: Any) -> dict[str, Any]:
    data = json.loads((FIXTURES / "extraction" / "vpp_article.json").read_text())
    data.update(overrides)
    return data


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        gemini_extraction_model="gemini-test-flash",
        taxonomy_categories=CATEGORIES,
        extraction_max_input_chars=120_000,
    )


@pytest.fixture
def vpp_doc() -> CleanDocument:
    return from_paste(VPP_TEXT)


class FakeGemini:
    """Returns queued responses and records every generate() call."""

    def __init__(self, *responses: str) -> None:
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def generate(self, ctx: Any, contents: Any, **kwargs: Any) -> str:
        self.calls.append({"ctx": ctx, "contents": contents, **kwargs})
        return self.responses.pop(0)
