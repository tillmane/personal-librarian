"""Helpers for per-user query scoping (decision 0004)."""

import uuid
from typing import Any, TypeVar

from sqlalchemy import Select, select

T = TypeVar("T")

# Tables allowed to exist without a user_id column.
UNSCOPED_TABLES = frozenset({"users", "alembic_version"})


def scoped(model: type[T], user_id: uuid.UUID) -> Select[tuple[T]]:
    """`select(model)` already filtered to one user. Use it as the start of every query."""
    column: Any = getattr(model, "user_id", None)
    if column is None:
        raise TypeError(f"{model.__name__} has no user_id column and cannot be scoped")
    return select(model).where(column == user_id)
