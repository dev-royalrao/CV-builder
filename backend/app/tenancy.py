"""Per-account data separation, enforced once for every query.

Each request runs with ``current_owner`` set to the logged-in account (by the auth
middleware). While it is set:

- every ORM SELECT, UPDATE and DELETE on an owned table (``OwnedMixin``) only
  sees that account's rows, and
- every new owned row is stamped with that account.

Code with no account (startup, the CLI, tests) runs unscoped. The admin
dashboard reads across accounts explicitly with ``all_owners()``.
"""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Mapper, ORMExecuteState, Session, with_loader_criteria

from app.models import OwnedMixin

current_owner: ContextVar[str | None] = ContextVar("current_owner", default=None)
_unscoped: ContextVar[bool] = ContextVar("unscoped_owner_access", default=False)


@contextmanager
def owner_scope(owner_id: str | None) -> Iterator[None]:
    """Run the block as ``owner_id`` (used by background work and the auth middleware)."""
    token = current_owner.set(owner_id)
    try:
        yield
    finally:
        current_owner.reset(token)


def owner_dir(base: Path) -> Path:
    """``base/<account>`` for the current account (``base`` itself when unscoped)."""
    owner = current_owner.get()
    if not owner:
        return base
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", owner):
        raise ValueError("Bad account id")
    return base / owner


@contextmanager
def all_owners() -> Iterator[None]:
    """Admin only: read across every account inside the block."""
    token = _unscoped.set(True)
    try:
        yield
    finally:
        _unscoped.reset(token)


@event.listens_for(Session, "do_orm_execute")
def _filter_by_owner(state: ORMExecuteState) -> None:
    owner = current_owner.get()
    if owner is None or _unscoped.get():
        return
    if not (state.is_select or state.is_update or state.is_delete):
        return
    if state.is_column_load or state.is_relationship_load:
        return
    state.statement = state.statement.options(
        with_loader_criteria(
            OwnedMixin,
            lambda cls: cls.owner_id == owner,
            include_aliases=True,
        )
    )


@event.listens_for(OwnedMixin, "before_insert", propagate=True)
def _stamp_owner(_mapper: Mapper[Any], _connection: Any, target: OwnedMixin) -> None:
    if target.owner_id is None:
        target.owner_id = current_owner.get()
