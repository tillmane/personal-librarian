import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class LlmContext:
    """Who and what an LLM call is for. Required on every call (decision 0004)."""

    user_id: uuid.UUID
    job_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.user_id, uuid.UUID):
            raise TypeError("LlmContext.user_id must be a UUID")
        if not self.job_id:
            raise ValueError("LlmContext.job_id is required")
