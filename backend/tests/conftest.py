import os
import time
import uuid
from collections.abc import Iterator
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.auth import TokenVerifier
from app.config import Settings

ISSUER = "https://test-clerk.example.com"
AZP = "http://localhost:3000"

_PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def make_token(
    sub: str = "user_test123",
    *,
    issuer: str = ISSUER,
    azp: str | None = AZP,
    expires_in: int = 300,
    signing_key: Any = None,
    **extra: Any,
) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "sub": sub,
        "iss": issuer,
        "iat": now,
        "nbf": now,
        "exp": now + expires_in,
        **extra,
    }
    if azp is not None:
        claims["azp"] = azp
    return jwt.encode(
        claims, signing_key or _PRIVATE_KEY, algorithm="RS256", headers={"kid": "test"}
    )


@pytest.fixture
def other_key() -> Any:
    return _OTHER_KEY


@pytest.fixture
def verifier() -> TokenVerifier:
    return TokenVerifier(
        issuer=ISSUER,
        authorized_parties=(AZP,),
        resolve_key=lambda _token: _PRIVATE_KEY.public_key(),
    )


# --- Database (integration tests). Skipped when TEST_DATABASE_URL is unset or unreachable.

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or Settings().test_database_url


@pytest.fixture(scope="session")
def db_engine() -> Iterator[Engine]:
    # CI sets REQUIRE_TEST_DB=1 so integration tests can't silently skip.
    unavailable = pytest.fail if os.environ.get("REQUIRE_TEST_DB") else pytest.skip
    if not TEST_DATABASE_URL:
        unavailable("TEST_DATABASE_URL not set")
    if not make_url(TEST_DATABASE_URL).database.endswith("_test"):
        pytest.fail("TEST_DATABASE_URL must name a database ending in _test (tables get dropped)")
    engine = create_engine(TEST_DATABASE_URL)
    try:
        with engine.connect() as conn:
            conn.execute(text("select 1"))
    except Exception as exc:
        unavailable(f"test database unreachable: {exc}")

    from alembic import command
    from alembic.config import Config

    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL
    from app.config import get_settings

    get_settings.cache_clear()
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield engine
    engine.dispose()


@pytest.fixture
def db(db_engine: Engine) -> Iterator[Session]:
    """A session inside a transaction that is rolled back after each test."""
    conn = db_engine.connect()
    trans = conn.begin()
    session = Session(bind=conn, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        trans.rollback()
        conn.close()


@pytest.fixture
def user_id(db: Session) -> uuid.UUID:
    from app.auth import get_or_create_user

    return get_or_create_user(db, f"user_{uuid.uuid4().hex[:8]}").id
