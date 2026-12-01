"""Extract and validate (Phase 1, Step 2; decision 0017).

`extract(doc, ctx)` sends a CleanDocument's text to Gemini Flash and returns a
Pydantic-validated `ExtractionResult`: title, summary, category, intent, terms with
definitions, and entities. Nothing here writes content to the database.
"""

from app.extraction.extract import ExtractionError, extract
from app.extraction.schema import (
    Entity,
    EntityType,
    Extraction,
    ExtractionResult,
    Intent,
    Term,
)

__all__ = [
    "Entity",
    "EntityType",
    "Extraction",
    "ExtractionError",
    "ExtractionResult",
    "Intent",
    "Term",
    "extract",
]
