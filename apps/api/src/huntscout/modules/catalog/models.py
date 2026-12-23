from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, Identity, func
from sqlalchemy.orm import Mapped, mapped_column

from huntscout.core.orm import Base


class Product(Base):
    """One listing in a workspace's catalog, with the newest known value of each figure."""

    __tablename__ = "products"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    marketplace: Mapped[str] = mapped_column(default="US")
    asin: Mapped[str]
    title: Mapped[str] = mapped_column(default="")
    brand: Mapped[str] = mapped_column(default="")
    category: Mapped[str] = mapped_column(default="")
    note: Mapped[str] = mapped_column(default="")
    weight_lb: Mapped[Decimal | None]
    length_in: Mapped[Decimal | None]
    width_in: Mapped[Decimal | None]
    height_in: Mapped[Decimal | None]
    price: Mapped[Decimal | None]
    rating: Mapped[Decimal | None]
    review_count: Mapped[int | None]
    bsr: Mapped[int | None]
    monthly_sales: Mapped[int | None]
    monthly_revenue: Mapped[Decimal | None]
    seller_count: Mapped[int | None]
    # figure name -> {"on": date, "source": "csv_import" | "manual", "label": "..."}
    current: Mapped[dict[str, Any]] = mapped_column(default=dict)
    observed_on: Mapped[date | None]
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class ProductImport(Base):
    """A record of one file that was loaded. Written once."""

    __tablename__ = "product_imports"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    filename: Mapped[str]
    source_label: Mapped[str]
    observed_on: Mapped[date]
    mapping: Mapped[dict[str, Any]]
    row_count: Mapped[int]
    created_count: Mapped[int]
    updated_count: Mapped[int]
    skipped_count: Mapped[int]
    problems: Mapped[list[Any]] = mapped_column(default=list)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ProductSnapshot(Base):
    """What was known about a product on one date, from one source."""

    __tablename__ = "product_snapshots"
    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    product_id: Mapped[UUID] = mapped_column(ForeignKey("products.id"))
    source: Mapped[str]
    source_label: Mapped[str]
    import_id: Mapped[UUID | None] = mapped_column(ForeignKey("product_imports.id"))
    observed_on: Mapped[date]
    price: Mapped[Decimal | None]
    rating: Mapped[Decimal | None]
    review_count: Mapped[int | None]
    bsr: Mapped[int | None]
    monthly_sales: Mapped[int | None]
    monthly_revenue: Mapped[Decimal | None]
    seller_count: Mapped[int | None]
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Watchlist(Base):
    __tablename__ = "watchlists"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str]
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"
    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    watchlist_id: Mapped[UUID] = mapped_column(ForeignKey("watchlists.id"), primary_key=True)
    product_id: Mapped[UUID] = mapped_column(ForeignKey("products.id"), primary_key=True)
    added_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    added_at: Mapped[datetime] = mapped_column(server_default=func.now())
