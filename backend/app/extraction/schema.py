"""Extraction output schema (decision 0017, spec Appendix A).

`Extraction` is what Gemini must return. It's validated with Pydantic before anything
uses it (spec §6). `gemini_response_schema()` builds the matching JSON Schema that
constrains Gemini's output. Pydantic stays the authority; the JSON Schema only makes
valid output more likely.
"""

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationInfo, field_validator, model_validator

from app.config import get_settings

MAX_TERMS = 25
MAX_ENTITIES = 40


class EntityType(StrEnum):
    PERSON = "person"
    ORGANIZATION = "organization"
    TOOL = "tool"
    SOFTWARE_LIBRARY = "software_library"
    LOCATION = "location"
    OTHER = "other"


class Intent(StrEnum):
    TUTORIAL = "tutorial"
    OPINION_ANALYSIS = "opinion_analysis"
    NEWS = "news"
    RESEARCH_REPORT = "research_report"
    REFERENCE = "reference"
    PRODUCT_SPEC = "product_spec"
    INTERVIEW_CONVERSATION = "interview_conversation"
    CASE_STUDY = "case_study"
    PROFILE = "profile"
    OTHER = "other"


class Term(BaseModel):
    term: str = Field(min_length=1, max_length=80)
    definition: str = Field(min_length=1, max_length=300)


class Entity(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    type: EntityType


class Extraction(BaseModel):
    """Validate with `Extraction.model_validate_json(raw, context={"categories": [...]})`.
    Without a context, the configured category list is used."""

    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=600)
    category: str
    category_fit: Literal["strong", "weak"]
    suggested_category: str | None = Field(default=None, max_length=60)
    intent: Intent
    terms: list[Term] = Field(default_factory=list, max_length=MAX_TERMS)
    entities: list[Entity] = Field(default_factory=list, max_length=MAX_ENTITIES)

    @field_validator("title", "summary", "suggested_category", mode="before")
    @classmethod
    def _strip(cls, value: Any) -> Any:
        return " ".join(value.split()) if isinstance(value, str) else value

    @field_validator("category")
    @classmethod
    def _known_category(cls, value: str, info: ValidationInfo) -> str:
        categories = _categories(info)
        if value not in categories:
            raise ValueError(f"category must be one of the configured list, got {value!r}")
        return value

    @model_validator(mode="after")
    def _suggestion_matches_fit(self) -> "Extraction":
        if self.suggested_category == "":
            self.suggested_category = None
        if self.category_fit == "weak" and not self.suggested_category:
            raise ValueError("suggested_category is required when category_fit is 'weak'")
        if self.category_fit == "strong" and self.suggested_category:
            raise ValueError("suggested_category must be null when category_fit is 'strong'")
        return self


def _categories(info: ValidationInfo) -> list[str]:
    context = info.context or {}
    return list(context.get("categories") or get_settings().taxonomy_categories)


class ExtractionResult(BaseModel):
    """A validated extraction plus what's needed to re-process it later (0017)."""

    extraction: Extraction
    model: str
    prompt_version: str
    input_chars: int
    truncated: bool
    dropped_ungrounded: int = 0
    attempts: int = 1


def gemini_response_schema(categories: list[str]) -> dict[str, Any]:
    """JSON Schema for Gemini's structured output, inlined (no $ref) and matching
    `Extraction`."""
    return {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "Clear, specific title, max 200 chars"},
            "summary": {"type": "string", "description": "Exactly two sentences"},
            "category": {"type": "string", "enum": list(categories)},
            "category_fit": {"type": "string", "enum": ["strong", "weak"]},
            "suggested_category": {
                "type": ["string", "null"],
                "description": "Short new category name when category_fit is weak, else null",
            },
            "intent": {"type": "string", "enum": [i.value for i in Intent]},
            "terms": {
                "type": "array",
                "maxItems": MAX_TERMS,
                "items": {
                    "type": "object",
                    "properties": {
                        "term": {"type": "string"},
                        "definition": {"type": "string"},
                    },
                    "required": ["term", "definition"],
                },
            },
            "entities": {
                "type": "array",
                "maxItems": MAX_ENTITIES,
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "type": {"type": "string", "enum": [t.value for t in EntityType]},
                    },
                    "required": ["name", "type"],
                },
            },
        },
        "required": [
            "title",
            "summary",
            "category",
            "category_fit",
            "suggested_category",
            "intent",
            "terms",
            "entities",
        ],
    }
