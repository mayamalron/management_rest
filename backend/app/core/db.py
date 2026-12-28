"""Database engine, sessions, and automatic tenant (restaurant) scoping.

Every model that inherits ``TenantMixin`` is filtered by the current restaurant on every
SELECT, and new rows get the current ``restaurant_id`` on flush. The restaurant is stored
in ``session.info["restaurant_id"]`` by the auth dependency, so endpoint code cannot forget
to scope a query. Code that legitimately needs to cross tenants (login, seed, migrations)
uses an unscoped session (no ``restaurant_id`` in ``session.info``).
"""

from collections.abc import Iterator
from uuid import UUID

from sqlalchemy import create_engine, event
from sqlalchemy.orm import ORMExecuteState, Session, sessionmaker, with_loader_criteria

from app.core.config import get_settings
from app.models.base import TenantMixin

TENANT_KEY = "restaurant_id"


class TenantViolation(Exception):
    """Raised when code tries to write a row belonging to another restaurant."""


def make_engine(url: str):
    return create_engine(url, pool_pre_ping=True)


engine = make_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def set_tenant(session: Session, restaurant_id: UUID) -> None:
    session.info[TENANT_KEY] = restaurant_id


def get_tenant(session: Session) -> UUID | None:
    return session.info.get(TENANT_KEY)


@event.listens_for(Session, "do_orm_execute")
def _scope_selects(state: ORMExecuteState) -> None:
    rid = state.session.info.get(TENANT_KEY)
    if rid is None or not (state.is_select or state.is_update or state.is_delete):
        return
    if state.execution_options.get("skip_tenant_scope"):
        return
    state.statement = state.statement.options(
        with_loader_criteria(
            TenantMixin,
            lambda cls: cls.restaurant_id == rid,
            include_aliases=True,
        )
    )


@event.listens_for(Session, "before_flush")
def _stamp_tenant(session: Session, _ctx, _instances) -> None:
    rid = session.info.get(TENANT_KEY)
    if rid is None:
        return
    for obj in list(session.new) + list(session.dirty):
        if not isinstance(obj, TenantMixin):
            continue
        if obj.restaurant_id is None:
            obj.restaurant_id = rid
        elif obj.restaurant_id != rid:
            raise TenantViolation(f"{type(obj).__name__} belongs to another restaurant")


def get_db() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    with SessionLocal() as session:
        yield session
