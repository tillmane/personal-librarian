import json

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.extraction.schema import (
    MAX_TERMS,
    Extraction,
    Intent,
    gemini_response_schema,
)
from tests.extraction.conftest import CATEGORIES, FIXTURES, payload

CTX = {"categories": CATEGORIES}


def validate(data: dict) -> Extraction:
    return Extraction.model_validate_json(json.dumps(data), context=CTX)


def test_valid_payload_passes() -> None:
    extraction = validate(payload())
    assert extraction.category == "Energy & Grid"
    assert extraction.intent == Intent.OPINION_ANALYSIS
    assert extraction.terms[0].term == "Virtual Power Plant"


def test_recorded_fixture_validates_against_default_categories() -> None:
    """Schema regression check (0002): re-run when the extraction model changes."""
    raw = (FIXTURES / "extraction" / "vpp_article.json").read_text()
    defaults = Settings(_env_file=None).taxonomy_categories  # type: ignore[call-arg]
    Extraction.model_validate_json(raw, context={"categories": defaults})


def test_whitespace_in_text_fields_is_collapsed() -> None:
    extraction = validate(payload(title="  How  VPPs\nwork "))
    assert extraction.title == "How VPPs work"


@pytest.mark.parametrize(
    "overrides",
    [
        {"category": "Gardening"},  # not in the list
        {"category_fit": "weak", "suggested_category": None},  # weak needs a suggestion
        {"category_fit": "strong", "suggested_category": "Grid Ops"},  # strong must be null
        {"category_fit": "maybe"},
        {"title": ""},
        {"title": "x" * 201},
        {"intent": "poetry"},
        {"terms": [{"term": "VPP", "definition": "d"}] * (MAX_TERMS + 1)},
        {"terms": [{"term": "VPP"}]},  # missing definition
        {"entities": [{"name": "Fervo", "type": "company"}]},
    ],
)
def test_invalid_payloads_fail(overrides: dict) -> None:
    with pytest.raises(ValidationError):
        validate(payload(**overrides))


def test_weak_fit_with_suggestion_passes() -> None:
    extraction = validate(
        payload(category="Other", category_fit="weak", suggested_category="Board Games")
    )
    assert extraction.suggested_category == "Board Games"


def test_invalid_json_fails() -> None:
    with pytest.raises(ValidationError):
        Extraction.model_validate_json("{not json", context=CTX)


def test_response_schema_matches_model() -> None:
    schema = gemini_response_schema(CATEGORIES)
    assert schema["properties"]["category"]["enum"] == CATEGORIES
    assert set(schema["required"]) == set(Extraction.model_fields)
    assert "$ref" not in json.dumps(schema)
