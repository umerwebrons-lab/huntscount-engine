from collections.abc import Iterator
from functools import lru_cache
from uuid import UUID

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from huntscout.core.config import get_settings


@lru_cache
def get_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True)


def get_tx() -> Iterator[Session]:
    """One transaction per request. Tenant settings below last until it ends."""
    with Session(get_engine(), expire_on_commit=False) as session, session.begin():
        yield session


def set_user_context(session: Session, user_id: UUID) -> None:
    session.execute(text("select set_config('app.user_id', :v, true)"), {"v": str(user_id)})


def set_org_context(session: Session, org_id: UUID) -> None:
    session.execute(text("select set_config('app.org_id', :v, true)"), {"v": str(org_id)})


def assert_rls_enforced(engine: Engine) -> None:
    with engine.connect() as conn:
        unsafe = conn.execute(
            text("select rolsuper or rolbypassrls from pg_roles where rolname = current_user")
        ).scalar_one()
    if unsafe:
        raise RuntimeError("database role bypasses row-level security; use the application role")
