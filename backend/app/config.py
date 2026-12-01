"""Application settings, loaded from environment variables.

Model IDs and embedding dimensionality live here, never in calling code
(decisions 0001, 0002, 0015).
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env.local", ".env.local"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Infrastructure
    database_url: str = "postgresql+psycopg://librarian:librarian@localhost:5432/librarian"
    redis_url: str = "redis://localhost:6379/0"
    # Integration tests only. Tables are dropped and recreated, so never point it at the dev DB.
    test_database_url: str | None = None
    cors_origins: list[str] = ["http://localhost:3000"]

    # Clerk (0012). The issuer is the Clerk Frontend API URL, e.g.
    # https://<slug>.clerk.accounts.dev. JWKS defaults to <issuer>/.well-known/jwks.json.
    clerk_issuer: str = ""
    clerk_jwks_url: str = ""
    # Origins allowed in the token's `azp` claim. Empty list skips the check.
    clerk_authorized_parties: list[str] = ["http://localhost:3000"]

    # Gemini (0001, 0002)
    gemini_api_key: str = Field(default="", repr=False)
    # Pinned to 3.5 while 3.8 returns intermittent 503/504s (Phase 0 handoff). Revisit
    # before Phase 4 bulk import; any change reruns the extraction schema tests (0002).
    gemini_extraction_model: str = "gemini-3.5-flash"
    gemini_embedding_model: str = "gemini-embedding-2"
    embedding_dimensions: int = 1536

    # Extraction (decision 0017). The category list is app-wide config, not per-user
    # data, so it can go in Gemini prompts (0005). Editing it marks older extractions
    # stale through the prompt version. "Other" must stay last.
    taxonomy_categories: list[str] = [
        "Energy & Grid",
        "Climate Tech",
        "Climate Policy & Science",
        "Economics",
        "Business & Strategy",
        "Careers & Leadership",
        "Community & Social Capital",
        "Public Policy & Government",
        "AI & Software",
        "Data & Analytics",
        "Science & Research",
        "Media & Communication",
        "Games & Culture",
        "Other",
    ]
    # Longer documents send the head and tail with a marker (about 30k tokens).
    extraction_max_input_chars: int = 120_000
    extraction_temperature: float = 0.2

    # Claude Sonnet via the Anthropic API (0015, superseding 0013).
    anthropic_api_key: str = Field(default="", repr=False)
    claude_sonnet_model: str = "claude-sonnet-5-5"

    # Client behavior for both providers. Without a timeout, an overloaded model can
    # hold a request open for minutes. Retries cover 429 and 5xx with backoff.
    gemini_timeout_seconds: float = 90.0
    anthropic_timeout_seconds: float = 120.0
    llm_max_retries: int = 2

    # Fetching and cleaning (decision 0016, spec §6).
    fetch_user_agent: str = "PersonalLibrarian/0.1 (+personal knowledge manager; single-user)"
    fetch_connect_timeout_seconds: float = 10.0
    fetch_read_timeout_seconds: float = 30.0
    fetch_max_redirects: int = 5
    fetch_max_html_bytes: int = 10 * 1024 * 1024
    fetch_max_pdf_bytes: int = 50 * 1024 * 1024
    # Minimum gap between requests to the same host, per process.
    fetch_min_host_interval_seconds: float = 1.0
    # Pages with fewer extracted words than this may get the headless-browser fallback.
    fetch_min_words: int = 200
    browser_timeout_seconds: float = 30.0

    @property
    def jwks_url(self) -> str:
        if self.clerk_jwks_url:
            return self.clerk_jwks_url
        return f"{self.clerk_issuer.rstrip('/')}/.well-known/jwks.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()
