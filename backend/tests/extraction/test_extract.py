import json
import uuid

import pytest

from app.extraction import ExtractionError, extract
from app.extraction.extract import ground
from app.extraction.schema import Extraction, Intent
from app.llm import LlmContext
from tests.extraction.conftest import CATEGORIES, FakeGemini, payload

CTX = LlmContext(user_id=uuid.uuid4(), job_id="job-extract-1")


def test_happy_path(settings, vpp_doc) -> None:  # type: ignore[no-untyped-def]
    gemini = FakeGemini(json.dumps(payload()))
    result = extract(vpp_doc, CTX, gemini, settings=settings)  # type: ignore[arg-type]

    assert result.extraction.title == "How Virtual Power Plants Keep the Grid Stable"
    assert result.extraction.intent == Intent.OPINION_ANALYSIS
    assert result.model == "gemini-test-flash"
    assert result.prompt_version.startswith("extract-v1+cat-")
    assert result.attempts == 1
    assert not result.truncated
    assert result.input_chars == len(vpp_doc.text)

    (call,) = gemini.calls
    assert call["ctx"] is CTX  # tagged with user and job (0004)
    assert call["response_mime_type"] == "application/json"
    assert call["response_schema"]["properties"]["category"]["enum"] == CATEGORIES
    assert call["temperature"] == settings.extraction_temperature
    assert str(CTX.user_id) not in json.dumps(call["contents"]) + call["system_instruction"]


def test_retry_after_invalid_output_includes_the_error(settings, vpp_doc) -> None:  # type: ignore[no-untyped-def]
    bad = json.dumps(payload(category="Gardening"))
    gemini = FakeGemini(bad, json.dumps(payload()))

    result = extract(vpp_doc, CTX, gemini, settings=settings)  # type: ignore[arg-type]

    assert result.attempts == 2
    retry_contents = gemini.calls[1]["contents"]
    assert len(retry_contents) == 2
    assert "did not pass validation" in retry_contents[1]
    assert "category" in retry_contents[1]


def test_two_failures_raise(settings, vpp_doc) -> None:  # type: ignore[no-untyped-def]
    gemini = FakeGemini("{not json", json.dumps(payload(intent="poetry")))
    with pytest.raises(ExtractionError, match="intent"):
        extract(vpp_doc, CTX, gemini, settings=settings)  # type: ignore[arg-type]
    assert len(gemini.calls) == 2


def test_ungrounded_terms_and_entities_are_dropped(settings, vpp_doc) -> None:  # type: ignore[no-untyped-def]
    data = payload()
    data["terms"].append({"term": "Carbon Capture", "definition": "Not in this text."})
    data["entities"].append({"name": "Fervo Energy", "type": "organization"})
    gemini = FakeGemini(json.dumps(data))

    result = extract(vpp_doc, CTX, gemini, settings=settings)  # type: ignore[arg-type]

    names = [t.term for t in result.extraction.terms]
    assert "Carbon Capture" not in names
    assert "Gas peaker plants" in names  # plural vs singular still matches
    assert [e.name for e in result.extraction.entities] == ["North America"]
    assert result.dropped_ungrounded == 2


def _extraction(**overrides) -> Extraction:  # type: ignore[no-untyped-def]
    return Extraction.model_validate(payload(**overrides), context={"categories": CATEGORIES})


def test_ground_merges_duplicates_case_insensitively() -> None:
    extraction = _extraction(
        terms=[
            {"term": "Virtual Power Plant", "definition": "first"},
            {"term": "virtual  power plants", "definition": "dupe"},
        ],
        entities=[
            {"name": "North America", "type": "location"},
            {"name": "north america", "type": "location"},
        ],
    )
    cleaned, dropped = ground(extraction, "A virtual power plant in North America.")
    assert [t.definition for t in cleaned.terms] == ["first"]
    assert len(cleaned.entities) == 1
    assert dropped == 0


def test_ground_handles_accents_and_punctuation() -> None:
    extraction = _extraction(
        terms=[{"term": "Société Générale", "definition": "A bank."}],
        entities=[{"name": "O'Donnell", "type": "person"}],
    )
    cleaned, dropped = ground(extraction, "Reported by James O’Donnell about Societe Generale.")
    assert dropped == 0
    assert len(cleaned.terms) == 1
    assert len(cleaned.entities) == 1
