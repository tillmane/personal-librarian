import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.auth import TokenVerifier, get_verifier
from app.db import get_db
from app.main import create_app
from tests.conftest import ISSUER, make_token


def test_valid_token_returns_claims(verifier: TokenVerifier) -> None:
    claims = verifier.verify(make_token("user_abc"))
    assert claims["sub"] == "user_abc"
    assert claims["iss"] == ISSUER


@pytest.mark.parametrize(
    "token_kwargs",
    [
        {"expires_in": -60},
        {"issuer": "https://evil.example.com"},
        {"azp": "https://evil.example.com"},
    ],
    ids=["expired", "wrong-issuer", "wrong-azp"],
)
def test_rejected_tokens(verifier: TokenVerifier, token_kwargs: dict) -> None:
    with pytest.raises(jwt.PyJWTError):
        verifier.verify(make_token(**token_kwargs))


def test_bad_signature_rejected(verifier: TokenVerifier, other_key) -> None:
    with pytest.raises(jwt.InvalidSignatureError):
        verifier.verify(make_token(signing_key=other_key))


def test_hs256_token_rejected(verifier: TokenVerifier) -> None:
    token = jwt.encode(
        {"sub": "x", "iss": ISSUER, "exp": 9999999999, "iat": 0},
        "a-long-enough-hmac-secret-for-sha256-tests",
        algorithm="HS256",
    )
    with pytest.raises(jwt.PyJWTError):
        verifier.verify(token)


def test_unconfigured_issuer_rejects_everything() -> None:
    v = TokenVerifier(issuer="", authorized_parties=(), resolve_key=lambda _t: None)
    with pytest.raises(jwt.InvalidTokenError):
        v.verify(make_token())


@pytest.fixture
def client_no_db(verifier: TokenVerifier) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_verifier] = lambda: verifier

    def no_db():
        yield None

    app.dependency_overrides[get_db] = no_db
    return TestClient(app)


def test_health_is_public(client_no_db: TestClient) -> None:
    assert client_no_db.get("/health").json() == {"status": "ok"}


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer not-a-jwt"}, {"Authorization": "Basic abc"}],
    ids=["missing", "garbage", "wrong-scheme"],
)
def test_me_requires_valid_token(client_no_db: TestClient, headers: dict) -> None:
    resp = client_no_db.get("/me", headers=headers)
    assert resp.status_code == 401


def test_me_rejects_expired_token(client_no_db: TestClient) -> None:
    resp = client_no_db.get(
        "/me", headers={"Authorization": f"Bearer {make_token(expires_in=-60)}"}
    )
    assert resp.status_code == 401


def test_me_creates_and_returns_user(verifier: TokenVerifier, db: Session) -> None:
    app = create_app()
    app.dependency_overrides[get_verifier] = lambda: verifier

    def test_db():
        yield db

    app.dependency_overrides[get_db] = test_db
    client = TestClient(app)

    first = client.get("/me", headers={"Authorization": f"Bearer {make_token('user_one')}"})
    again = client.get("/me", headers={"Authorization": f"Bearer {make_token('user_one')}"})
    other = client.get("/me", headers={"Authorization": f"Bearer {make_token('user_two')}"})

    assert first.status_code == 200
    assert first.json() == again.json()
    assert other.json()["user_id"] != first.json()["user_id"]
