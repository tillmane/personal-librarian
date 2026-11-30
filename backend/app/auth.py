"""Clerk session token verification (decision 0012).

Every route except /health depends on `get_current_user`. Tokens are verified
against Clerk's JWKS (signature, exp/nbf, issuer, and azp). The Clerk user ID
(`sub`) is mapped to the app's own users row, which is created on first sign-in.
"""

from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.models import User

KeyResolver = Callable[[str], Any]


@dataclass(frozen=True)
class TokenVerifier:
    issuer: str
    authorized_parties: tuple[str, ...]
    resolve_key: KeyResolver
    leeway_seconds: int = 5

    def verify(self, token: str) -> dict[str, Any]:
        if not self.issuer:
            raise jwt.InvalidTokenError("CLERK_ISSUER is not configured")
        key = self.resolve_key(token)
        claims = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            issuer=self.issuer,
            leeway=self.leeway_seconds,
            options={"require": ["exp", "iat", "sub", "iss"]},
        )
        if self.authorized_parties:
            azp = claims.get("azp")
            if azp is not None and azp not in self.authorized_parties:
                raise jwt.InvalidTokenError("azp not allowed")
        return claims


@lru_cache
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, cache_keys=True, lifespan=3600)


def get_verifier(settings: Annotated[Settings, Depends(get_settings)]) -> TokenVerifier:
    client = _jwks_client(settings.jwks_url)
    return TokenVerifier(
        issuer=settings.clerk_issuer,
        authorized_parties=tuple(settings.clerk_authorized_parties),
        resolve_key=lambda token: client.get_signing_key_from_jwt(token).key,
    )


_bearer = HTTPBearer(auto_error=False)


def _unauthorized(detail: str = "Not authenticated") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_or_create_user(db: Session, clerk_user_id: str) -> User:
    db.execute(
        insert(User)
        .values(clerk_user_id=clerk_user_id)
        .on_conflict_do_nothing(index_elements=[User.clerk_user_id])
    )
    return db.execute(select(User).where(User.clerk_user_id == clerk_user_id)).scalar_one()


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    verifier: Annotated[TokenVerifier, Depends(get_verifier)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized()
    try:
        claims = verifier.verify(credentials.credentials)
    except (jwt.PyJWTError, jwt.PyJWKClientError) as exc:
        raise _unauthorized("Invalid token") from exc
    return get_or_create_user(db, claims["sub"])


CurrentUser = Annotated[User, Depends(get_current_user)]
