from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, Identity, func
from sqlalchemy.orm import Mapped, mapped_column

from huntscout.core.orm import Base


class ProviderConnection(Base):
    """A workspace's link to one data source: its credential and the last live check."""

    __tablename__ = "provider_connections"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    provider_key: Mapped[str]
    credential: Mapped[bytes | None]
    credential_set_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    credential_set_at: Mapped[datetime | None]
    last_check_at: Mapped[datetime | None]
    last_check_ok: Mapped[bool | None]
    last_check_detail: Mapped[str | None]


class ProviderCall(Base):
    """One real network call to a data source. Cached answers are not calls."""

    __tablename__ = "provider_calls"
    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    provider_key: Mapped[str]
    operation: Mapped[str]
    ok: Mapped[bool]
    status_code: Mapped[int | None]
    duration_ms: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ProviderCache(Base):
    __tablename__ = "provider_cache"
    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"), primary_key=True)
    provider_key: Mapped[str] = mapped_column(primary_key=True)
    cache_key: Mapped[str] = mapped_column(primary_key=True)
    payload: Mapped[dict[str, Any]]
    fetched_at: Mapped[datetime]
    expires_at: Mapped[datetime]
