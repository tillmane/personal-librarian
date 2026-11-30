import uuid

import pytest
from sqlalchemy.orm import Session

from app.auth import get_or_create_user
from app.models import Base, LlmCall, User
from app.scoping import UNSCOPED_TABLES, scoped


def test_every_table_has_non_null_user_id() -> None:
    """Decision 0004: every record has a user_id. Add new exceptions to UNSCOPED_TABLES only
    with a decision record."""
    for name, table in Base.metadata.tables.items():
        if name in UNSCOPED_TABLES:
            continue
        assert "user_id" in table.c, f"table {name} has no user_id column"
        col = table.c.user_id
        assert not col.nullable, f"{name}.user_id must be NOT NULL"
        assert any(fk.column.table.name == "users" for fk in col.foreign_keys), (
            f"{name}.user_id must reference users.id"
        )


def test_scoped_rejects_unscoped_model() -> None:
    with pytest.raises(TypeError):
        scoped(User, uuid.uuid4())


def test_scoped_filters_by_user() -> None:
    uid = uuid.uuid4()
    sql = str(scoped(LlmCall, uid).compile(compile_kwargs={"literal_binds": True}))
    assert "llm_calls.user_id" in sql
    assert uid.hex in sql.replace("-", "")


def _call(user_id: uuid.UUID) -> LlmCall:
    return LlmCall(
        user_id=user_id,
        job_id="j",
        provider="gemini",
        operation="generate",
        model="m",
        latency_ms=1,
        status="ok",
    )


def test_scoped_query_returns_only_own_rows(db: Session) -> None:
    a = get_or_create_user(db, "user_a").id
    b = get_or_create_user(db, "user_b").id
    db.add_all([_call(a), _call(a), _call(b)])
    db.flush()
    assert len(db.execute(scoped(LlmCall, a)).scalars().all()) == 2
    assert len(db.execute(scoped(LlmCall, b)).scalars().all()) == 1


def test_get_or_create_user_is_idempotent(db: Session) -> None:
    assert get_or_create_user(db, "user_x").id == get_or_create_user(db, "user_x").id
