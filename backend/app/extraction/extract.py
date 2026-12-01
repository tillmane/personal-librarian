"""Gemini Flash extraction with Pydantic validation (decision 0017).

One call per document. If the output fails validation, the call is retried once with
the validation error. After validation, terms and entities are de-duplicated and any
whose name doesn't appear in the document are dropped (a guard against hallucination).
"""

import logging
import re
import unicodedata

from pydantic import ValidationError

from app.config import Settings, get_settings
from app.extraction.prompt import RETRY_INSTRUCTION, build_prompt, prompt_version
from app.extraction.schema import (
    MAX_ENTITIES,
    MAX_TERMS,
    Entity,
    Extraction,
    ExtractionResult,
    Term,
    gemini_response_schema,
)
from app.ingest.types import CleanDocument
from app.llm import GeminiClient, LlmContext

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 2
_WORD = re.compile(r"[^\W_]+")


class ExtractionError(Exception):
    """Gemini's output failed validation on every attempt."""


def extract(
    doc: CleanDocument,
    ctx: LlmContext,
    gemini: GeminiClient | None = None,
    *,
    settings: Settings | None = None,
) -> ExtractionResult:
    settings = settings or get_settings()
    gemini = gemini or GeminiClient(settings)
    categories = list(settings.taxonomy_categories)
    prompt = build_prompt(
        doc,
        categories=categories,
        max_chars=settings.extraction_max_input_chars,
        max_terms=MAX_TERMS,
        max_entities=MAX_ENTITIES,
    )
    schema = gemini_response_schema(categories)

    contents: list[str] = [prompt.user_message]
    last_error = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        raw = gemini.generate(
            ctx,
            contents,
            system_instruction=prompt.system_instruction,
            response_mime_type="application/json",
            response_schema=schema,
            temperature=settings.extraction_temperature,
        )
        try:
            extraction = Extraction.model_validate_json(raw, context={"categories": categories})
        except ValidationError as exc:
            last_error = _short_error(exc)
            log.info("extraction attempt %d failed validation: %s", attempt, last_error)
            contents = [prompt.user_message, RETRY_INSTRUCTION.format(error=last_error)]
            continue

        cleaned, dropped = ground(extraction, doc.text)
        return ExtractionResult(
            extraction=cleaned,
            model=settings.gemini_extraction_model,
            prompt_version=prompt_version(categories),
            input_chars=prompt.input_chars,
            truncated=prompt.truncated,
            dropped_ungrounded=dropped,
            attempts=attempt,
        )

    raise ExtractionError(
        f"Extraction failed validation after {MAX_ATTEMPTS} attempts: {last_error}"
    )


def ground(extraction: Extraction, text: str) -> tuple[Extraction, int]:
    """De-duplicate terms and entities, and drop those not found in the document.

    Matching is lenient: every word of the name (case-insensitive, ignoring a plural
    "s") must appear somewhere in the document. That keeps "Virtual Power Plants" for a
    document that says "virtual power plant", but drops names the document never uses.
    """
    vocabulary = {_stem(w) for w in _words(text)}

    def grounded(name: str) -> bool:
        words = [_stem(w) for w in _words(name)]
        return bool(words) and all(w in vocabulary for w in words)

    dropped = 0
    terms: list[Term] = []
    seen_terms: set[str] = set()
    for term in extraction.terms:
        key = _key(term.term)
        if key in seen_terms:
            continue
        seen_terms.add(key)
        if not grounded(term.term):
            dropped += 1
            continue
        terms.append(Term(term=" ".join(term.term.split()), definition=term.definition.strip()))

    entities: list[Entity] = []
    seen_entities: set[tuple[str, str]] = set()
    for entity in extraction.entities:
        entity_key = (_key(entity.name), entity.type.value)
        if entity_key in seen_entities:
            continue
        seen_entities.add(entity_key)
        if not grounded(entity.name):
            dropped += 1
            continue
        entities.append(Entity(name=" ".join(entity.name.split()), type=entity.type))

    return extraction.model_copy(update={"terms": terms, "entities": entities}), dropped


def _words(text: str) -> list[str]:
    """Lowercase words with accents removed. Any other non-letter, non-digit character
    (including curly apostrophes) separates words, and non-Latin letters are kept."""
    decomposed = unicodedata.normalize("NFKD", text)
    folded = "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()
    return _WORD.findall(folded)


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def _key(name: str) -> str:
    return " ".join(_stem(w) for w in _words(name))


def _short_error(exc: ValidationError) -> str:
    parts = []
    for error in exc.errors()[:8]:
        location = ".".join(str(p) for p in error["loc"]) or "(root)"
        parts.append(f"{location}: {error['msg']}")
    return "; ".join(parts)
