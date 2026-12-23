"""The product catalog: imports, products with their dated history, and watchlists."""

from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, model_validator
from sqlalchemy import ColumnElement, Numeric, cast, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError

from huntscout.core.config import Settings
from huntscout.core.errors import AppError, not_found
from huntscout.modules.catalog import csvfile
from huntscout.modules.catalog.models import (
    Product,
    ProductImport,
    ProductSnapshot,
    Watchlist,
    WatchlistItem,
)
from huntscout.modules.finance.money import Number
from huntscout.modules.identity import service as identity
from huntscout.modules.identity.deps import OrgActor
from huntscout.modules.providers import service as providers

MARKETPLACE = "US"
FIGURES = (
    "price",
    "rating",
    "review_count",
    "bsr",
    "monthly_sales",
    "monthly_revenue",
    "seller_count",
)
# Nobody outside Amazon observes another seller's sales: these are always somebody's estimate.
ESTIMATES = {"monthly_sales", "monthly_revenue"}
DETAILS = ("title", "brand", "category")
MEASURES = ("weight_lb", "length_in", "width_in", "height_in")
MAX_PROBLEMS = 100
MAX_HISTORY = 500
_CENTS = Decimal("0.01")


def _plain(value: Decimal) -> str:
    return format(value.normalize(), "f")


# Money keeps its cents; other decimals drop trailing zeros. Both travel as text.
MoneyOut = Annotated[Decimal, PlainSerializer(lambda v: format(v, "f"), return_type=str)]
DecimalOut = Annotated[Decimal, PlainSerializer(_plain, return_type=str)]
Asin = Annotated[str, Field(pattern=r"^[A-Z0-9]{10}$")]


def today() -> date:
    return datetime.now(UTC).date()


def data_class(figure: str, source: str) -> str:
    if figure in ESTIMATES:
        return "provider_estimate"
    return "observed" if source == "amazon_sp_api" else "user_supplied"


class FigureInfo(BaseModel):
    """Where the current value of one figure came from."""

    on: date
    source: str
    label: str
    data_class: str


class ProductOut(BaseModel):
    asin: str
    marketplace: str
    title: str
    brand: str
    category: str
    note: str
    weight_lb: DecimalOut | None
    length_in: DecimalOut | None
    width_in: DecimalOut | None
    height_in: DecimalOut | None
    price: MoneyOut | None
    rating: DecimalOut | None
    review_count: int | None
    bsr: int | None
    monthly_sales: int | None
    monthly_revenue: MoneyOut | None
    seller_count: int | None
    # Derived: estimated revenue a month for each review the listing has.
    revenue_per_review: MoneyOut | None
    figures: dict[str, FigureInfo]
    observed_on: date | None
    watchlists: list[UUID]
    updated_at: datetime


def revenue_per_review(revenue: Decimal | None, reviews: int | None) -> Decimal | None:
    if revenue is None or not reviews:
        return None
    return (revenue / reviews).quantize(_CENTS, ROUND_HALF_UP)


def _product_out(product: Product, watchlists: Sequence[UUID] = ()) -> ProductOut:
    figures = {
        name: FigureInfo(
            on=date.fromisoformat(info["on"]),
            source=info["source"],
            label=info["label"],
            data_class=data_class(name, info["source"]),
        )
        for name, info in product.current.items()
        if name in FIGURES
    }
    return ProductOut(
        asin=product.asin,
        marketplace=product.marketplace,
        title=product.title,
        brand=product.brand,
        category=product.category,
        note=product.note,
        weight_lb=product.weight_lb,
        length_in=product.length_in,
        width_in=product.width_in,
        height_in=product.height_in,
        price=product.price,
        rating=product.rating,
        review_count=product.review_count,
        bsr=product.bsr,
        monthly_sales=product.monthly_sales,
        monthly_revenue=product.monthly_revenue,
        seller_count=product.seller_count,
        revenue_per_review=revenue_per_review(product.monthly_revenue, product.review_count),
        figures=figures,
        observed_on=product.observed_on,
        watchlists=list(watchlists),
        updated_at=product.updated_at.astimezone(UTC),
    )


def _find(actor: OrgActor, asin: str) -> Product:
    product = actor.session.scalar(
        select(Product).where(
            Product.org_id == actor.org_id,
            Product.marketplace == MARKETPLACE,
            Product.asin == asin.upper(),
        )
    )
    if product is None:
        raise not_found()
    return product


class Stats(BaseModel):
    """The size of the catalog, and a mark that changes whenever its contents do."""

    total: int
    priced: int
    measured: int
    newest: date | None
    fingerprint: str


def stats(actor: OrgActor) -> Stats:
    mine = (Product.org_id == actor.org_id, Product.marketplace == MARKETPLACE)
    measured = func.count().filter(*(getattr(Product, name).is_not(None) for name in MEASURES))
    total, priced, sized, newest, changed = actor.session.execute(
        select(
            func.count(),
            func.count(Product.price),
            measured,
            func.max(Product.observed_on),
            func.max(Product.updated_at),
        ).where(*mine)
    ).one()
    stamp = changed.astimezone(UTC).isoformat() if changed else "empty"
    return Stats(
        total=total, priced=priced, measured=sized, newest=newest, fingerprint=f"{total}:{stamp}"
    )


def everything(actor: OrgActor, limit: int) -> list[ProductOut]:
    """Every product in the catalog up to a limit, in ASIN order, for analysis."""
    products = actor.session.scalars(
        select(Product)
        .where(Product.org_id == actor.org_id, Product.marketplace == MARKETPLACE)
        .order_by(Product.asin)
        .limit(limit)
    ).all()
    return [_product_out(product) for product in products]


def by_asins(actor: OrgActor, asins: Sequence[str]) -> list[ProductOut]:
    """The products with these ASINs that are in the catalog, in ASIN order."""
    found: list[Product] = []
    for chunk in _chunks(list(asins), 1000):
        found.extend(
            actor.session.scalars(
                select(Product).where(
                    Product.org_id == actor.org_id,
                    Product.marketplace == MARKETPLACE,
                    Product.asin.in_(chunk),
                )
            )
        )
    return [_product_out(product) for product in sorted(found, key=lambda p: p.asin)]


def _chunks[T](items: Sequence[T], size: int) -> Iterable[Sequence[T]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def recompute(actor: OrgActor, products: Sequence[Product]) -> None:
    """Sets each product's current figures from its whole history.

    For every figure the newest dated value wins, so loading an older file never
    overwrites newer numbers, and loading a file again cannot leave stale ones behind.
    """
    by_id = {product.id: product for product in products}
    for product in products:
        for name in FIGURES:
            setattr(product, name, None)
        product.current = {}
        product.observed_on = None
    for ids in _chunks(list(by_id), 1000):
        snapshots = actor.session.scalars(
            select(ProductSnapshot)
            .where(ProductSnapshot.org_id == actor.org_id, ProductSnapshot.product_id.in_(ids))
            .order_by(ProductSnapshot.observed_on, ProductSnapshot.id)
        )
        for snapshot in snapshots:
            product = by_id[snapshot.product_id]
            current = dict(product.current)
            for name in FIGURES:
                value = getattr(snapshot, name)
                if value is None:
                    continue
                setattr(product, name, value)
                current[name] = {
                    "on": snapshot.observed_on.isoformat(),
                    "source": snapshot.source,
                    "label": snapshot.source_label,
                }
            product.current = current
    for product in products:
        dates = [info["on"] for info in product.current.values()]
        product.observed_on = date.fromisoformat(max(dates)) if dates else None


def _upsert_snapshots(actor: OrgActor, rows: list[dict[str, Any]]) -> None:
    for chunk in _chunks(rows, 500):
        statement = insert(ProductSnapshot).values(list(chunk))
        actor.session.execute(
            statement.on_conflict_do_update(
                index_elements=["org_id", "product_id", "observed_on", "source", "source_label"],
                set_={name: getattr(statement.excluded, name) for name in FIGURES}
                | {"import_id": statement.excluded.import_id},
            )
        )


# --- imports -----------------------------------------------------------------------------


class PreviewIn(BaseModel):
    content: str = Field(min_length=1, max_length=csvfile.MAX_CHARS)


class TargetOut(BaseModel):
    key: str
    label: str
    required: bool


class PreviewOut(BaseModel):
    headers: list[str]
    row_count: int
    sample: list[list[str]]
    targets: list[TargetOut]
    # For each field, the column that probably holds it. The user confirms or changes it.
    suggested: dict[str, str | None]


def _read(content: str) -> tuple[list[str], list[list[str]]]:
    try:
        return csvfile.read(content)
    except csvfile.FileProblem as exc:
        raise AppError(422, "invalid_file", str(exc)) from exc


def preview(body: PreviewIn) -> PreviewOut:
    headers, data = _read(body.content)
    return PreviewOut(
        headers=headers,
        row_count=len(data),
        sample=[[cell.strip()[:120] for cell in row[: len(headers)]] for row in data[:5]],
        targets=[
            TargetOut(key=t.key, label=t.label, required=t.key == "asin") for t in csvfile.TARGETS
        ],
        suggested=csvfile.suggest(headers),
    )


class ImportIn(BaseModel):
    filename: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=csvfile.MAX_CHARS)
    mapping: dict[str, str | None] = Field(max_length=40)
    # What the file is, in the user's words: it is shown beside every figure it supplied.
    source_label: str = Field(min_length=1, max_length=80)
    # The date the figures were true, which is not always the day they are loaded.
    observed_on: date


class Problem(BaseModel):
    line: int
    message: str


class ImportOut(BaseModel):
    id: UUID
    filename: str
    source_label: str
    observed_on: date
    row_count: int
    created_count: int
    updated_count: int
    skipped_count: int
    problems: list[Problem]
    created_at: datetime


def _import_out(record: ProductImport) -> ImportOut:
    return ImportOut(
        id=record.id,
        filename=record.filename,
        source_label=record.source_label,
        observed_on=record.observed_on,
        row_count=record.row_count,
        created_count=record.created_count,
        updated_count=record.updated_count,
        skipped_count=record.skipped_count,
        problems=[Problem(**problem) for problem in record.problems],
        created_at=record.created_at.astimezone(UTC),
    )


def _check_mapping(mapping: dict[str, str | None], headers: list[str]) -> dict[str, str | None]:
    unknown = set(mapping) - set(csvfile.BY_KEY)
    if unknown:
        raise AppError(422, "invalid_mapping", f"Unknown field: {sorted(unknown)[0]}.")
    used = [header for header in mapping.values() if header]
    missing = next((header for header in used if header not in headers), None)
    if missing is not None:
        raise AppError(422, "invalid_mapping", f"The file has no column named “{missing[:80]}”.")
    if len(set(used)) != len(used):
        raise AppError(422, "invalid_mapping", "A column can fill only one field.")
    if not mapping.get("asin"):
        raise AppError(422, "invalid_mapping", "Choose the column that holds the ASIN.")
    return mapping


def run_import(actor: OrgActor, body: ImportIn) -> ImportOut:
    if body.observed_on > today():
        raise AppError(422, "invalid_request", "The date of the figures cannot be in the future.")
    headers, data = _read(body.content)
    mapping = _check_mapping(body.mapping, headers)
    label = " ".join(body.source_label.split())
    rows = csvfile.parse_rows(headers, data, mapping)

    problems: list[dict[str, Any]] = [
        {"line": row.line, "message": "; ".join(row.problems)} for row in rows if row.problems
    ]
    usable: dict[str, csvfile.Row] = {}
    for row in rows:
        if row.asin is None:
            continue
        if row.asin in usable:
            earlier = usable[row.asin].line
            problems.append(
                {
                    "line": earlier,
                    "message": f"Same ASIN as line {row.line}; the later line was used",
                }
            )
        usable[row.asin] = row
    skipped = sum(1 for row in rows if row.asin is None)
    if not usable:
        raise AppError(422, "invalid_file", "No row has a usable ASIN in the chosen column.")

    session = actor.session
    existing: dict[str, Product] = {}
    for asins in _chunks(list(usable), 1000):
        found = session.scalars(
            select(Product).where(
                Product.org_id == actor.org_id,
                Product.marketplace == MARKETPLACE,
                Product.asin.in_(asins),
            )
        )
        existing.update({product.asin: product for product in found})

    record = ProductImport(
        org_id=actor.org_id,
        filename=body.filename.strip()[:200],
        source_label=label,
        observed_on=body.observed_on,
        mapping={key: value for key, value in mapping.items() if value},
        row_count=len(rows),
        created_count=len(usable) - len(existing),
        updated_count=len(existing),
        skipped_count=skipped,
        problems=sorted(problems, key=lambda p: p["line"])[:MAX_PROBLEMS],
        created_by=actor.user.id,
    )
    session.add(record)

    touched: list[Product] = []
    for asin, row in usable.items():
        product = existing.get(asin)
        if product is None:
            product = Product(
                org_id=actor.org_id, marketplace=MARKETPLACE, asin=asin, created_by=actor.user.id
            )
            session.add(product)
        for name in (*DETAILS, *MEASURES):
            if name in row.values:
                setattr(product, name, row.values[name])
        touched.append(product)
    session.flush()

    snapshots = [
        {
            "org_id": actor.org_id,
            "product_id": product.id,
            "source": "csv_import",
            "source_label": label,
            "import_id": record.id,
            "observed_on": body.observed_on,
            "created_by": actor.user.id,
            **{name: usable[product.asin].values.get(name) for name in FIGURES},
        }
        for product in touched
        if any(name in usable[product.asin].values for name in FIGURES)
    ]
    _upsert_snapshots(actor, snapshots)
    recompute(actor, touched)
    identity.audit(
        session,
        actor.org_id,
        actor.user.id,
        "catalog.imported",
        str(record.id),
        {"rows": len(rows), "created": record.created_count, "updated": record.updated_count},
    )
    session.flush()
    session.refresh(record)
    return _import_out(record)


def list_imports(actor: OrgActor) -> list[ImportOut]:
    records = actor.session.scalars(
        select(ProductImport)
        .where(ProductImport.org_id == actor.org_id)
        .order_by(ProductImport.created_at.desc())
        .limit(20)
    )
    return [_import_out(record) for record in records]


# --- products ----------------------------------------------------------------------------

Sort = Literal[
    "updated",
    "asin",
    "title",
    "price",
    "rating",
    "reviews",
    "bsr",
    "sales",
    "revenue",
    "sellers",
    "revenue_per_review",
]


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    q: str | None = Field(default=None, max_length=80)
    category: str | None = Field(default=None, max_length=200)
    watchlist: UUID | None = None
    min_price: Number | None = Field(default=None, ge=0)
    max_price: Number | None = Field(default=None, ge=0)
    min_rating: Number | None = Field(default=None, ge=0, le=5)
    max_rating: Number | None = Field(default=None, ge=0, le=5)
    min_reviews: int | None = Field(default=None, ge=0)
    max_reviews: int | None = Field(default=None, ge=0)
    min_bsr: int | None = Field(default=None, ge=1)
    max_bsr: int | None = Field(default=None, ge=1)
    min_sales: int | None = Field(default=None, ge=0)
    min_revenue: Number | None = Field(default=None, ge=0)
    max_sellers: int | None = Field(default=None, ge=0)
    sort: Sort = "updated"
    dir: Literal["asc", "desc"] = "desc"
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=100_000)


class Page(BaseModel):
    items: list[ProductOut]
    total: int
    limit: int
    offset: int
    # Every category in the catalog, for the filter.
    categories: list[str]


_PER_REVIEW = Product.monthly_revenue / cast(func.nullif(Product.review_count, 0), Numeric)
_SORTS: dict[str, Any] = {
    "updated": Product.updated_at,
    "asin": Product.asin,
    "title": Product.title,
    "price": Product.price,
    "rating": Product.rating,
    "reviews": Product.review_count,
    "bsr": Product.bsr,
    "sales": Product.monthly_sales,
    "revenue": Product.monthly_revenue,
    "sellers": Product.seller_count,
    "revenue_per_review": _PER_REVIEW,
}


def _conditions(actor: OrgActor, filters: Filters) -> list[ColumnElement[bool]]:
    """A filter on a figure leaves out products that do not have that figure."""
    conditions: list[ColumnElement[bool]] = [
        Product.org_id == actor.org_id,
        Product.marketplace == MARKETPLACE,
    ]
    if filters.q and filters.q.strip():
        words = filters.q.strip()
        conditions.append(
            or_(
                Product.title.icontains(words, autoescape=True),
                Product.brand.icontains(words, autoescape=True),
                Product.asin == words.upper(),
            )
        )
    if filters.category:
        conditions.append(Product.category == filters.category)
    if filters.watchlist:
        conditions.append(
            Product.id.in_(
                select(WatchlistItem.product_id).where(
                    WatchlistItem.org_id == actor.org_id,
                    WatchlistItem.watchlist_id == filters.watchlist,
                )
            )
        )
    bounds: list[tuple[Any, Any, Any]] = [
        (Product.price, filters.min_price, filters.max_price),
        (Product.rating, filters.min_rating, filters.max_rating),
        (Product.review_count, filters.min_reviews, filters.max_reviews),
        (Product.bsr, filters.min_bsr, filters.max_bsr),
        (Product.monthly_sales, filters.min_sales, None),
        (Product.monthly_revenue, filters.min_revenue, None),
        (Product.seller_count, None, filters.max_sellers),
    ]
    for column, low, high in bounds:
        if low is not None:
            conditions.append(column >= low)
        if high is not None:
            conditions.append(column <= high)
    return conditions


def _memberships(actor: OrgActor, product_ids: Sequence[UUID]) -> dict[UUID, list[UUID]]:
    found: dict[UUID, list[UUID]] = {}
    if product_ids:
        rows = actor.session.execute(
            select(WatchlistItem.product_id, WatchlistItem.watchlist_id).where(
                WatchlistItem.org_id == actor.org_id, WatchlistItem.product_id.in_(product_ids)
            )
        )
        for product_id, watchlist_id in rows:
            found.setdefault(product_id, []).append(watchlist_id)
    return found


def list_products(actor: OrgActor, filters: Filters) -> Page:
    conditions = _conditions(actor, filters)
    total = actor.session.scalar(select(func.count()).select_from(Product).where(*conditions)) or 0
    column = _SORTS[filters.sort]
    order = column.asc() if filters.dir == "asc" else column.desc()
    products = actor.session.scalars(
        select(Product)
        .where(*conditions)
        .order_by(order.nulls_last(), Product.asin)
        .limit(filters.limit)
        .offset(filters.offset)
    ).all()
    memberships = _memberships(actor, [product.id for product in products])
    categories = actor.session.scalars(
        select(Product.category)
        .where(Product.org_id == actor.org_id, Product.category != "")
        .distinct()
        .order_by(Product.category)
        .limit(500)
    ).all()
    return Page(
        items=[_product_out(product, memberships.get(product.id, ())) for product in products],
        total=total,
        limit=filters.limit,
        offset=filters.offset,
        categories=list(categories),
    )


class SnapshotOut(BaseModel):
    id: int
    observed_on: date
    source: str
    source_label: str
    price: MoneyOut | None
    rating: DecimalOut | None
    review_count: int | None
    bsr: int | None
    monthly_sales: int | None
    monthly_revenue: MoneyOut | None
    seller_count: int | None


class ProductDetail(BaseModel):
    product: ProductOut
    # Oldest first. Each entry is what one source said on one date.
    history: list[SnapshotOut]


def get_product(actor: OrgActor, asin: str) -> ProductDetail:
    product = _find(actor, asin)
    snapshots = actor.session.scalars(
        select(ProductSnapshot)
        .where(ProductSnapshot.org_id == actor.org_id, ProductSnapshot.product_id == product.id)
        .order_by(ProductSnapshot.observed_on.desc(), ProductSnapshot.id.desc())
        .limit(MAX_HISTORY)
    ).all()
    memberships = _memberships(actor, [product.id])
    return ProductDetail(
        product=_product_out(product, memberships.get(product.id, ())),
        history=[
            SnapshotOut(
                id=s.id,
                observed_on=s.observed_on,
                source=s.source,
                source_label=s.source_label,
                **{name: getattr(s, name) for name in FIGURES},
            )
            for s in reversed(snapshots)
        ],
    )


def histories(actor: OrgActor, asins: Sequence[str], since: date) -> dict[str, list[SnapshotOut]]:
    """The dated readings of these products from `since` on, oldest first, for analysis."""
    found: dict[str, list[SnapshotOut]] = {}
    for chunk in _chunks(list(asins), 1000):
        rows = actor.session.execute(
            select(Product.asin, ProductSnapshot)
            .join(ProductSnapshot, ProductSnapshot.product_id == Product.id)
            .where(
                Product.org_id == actor.org_id,
                Product.marketplace == MARKETPLACE,
                Product.asin.in_(chunk),
                ProductSnapshot.org_id == actor.org_id,
                ProductSnapshot.observed_on >= since,
            )
            .order_by(Product.asin, ProductSnapshot.observed_on, ProductSnapshot.id)
        )
        for asin, s in rows:
            found.setdefault(asin, []).append(
                SnapshotOut(
                    id=s.id,
                    observed_on=s.observed_on,
                    source=s.source,
                    source_label=s.source_label,
                    **{name: getattr(s, name) for name in FIGURES},
                )
            )
    return found


Measure = Annotated[Number, Field(ge=0, le=99999, decimal_places=4)]


class ProductIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    asin: Asin
    title: str = Field(default="", max_length=500)
    brand: str = Field(default="", max_length=120)
    category: str = Field(default="", max_length=200)
    note: str = Field(default="", max_length=2000)
    weight_lb: Measure | None = None
    length_in: Measure | None = None
    width_in: Measure | None = None
    height_in: Measure | None = None


def create_product(actor: OrgActor, body: ProductIn) -> ProductDetail:
    product = Product(
        org_id=actor.org_id,
        marketplace=MARKETPLACE,
        created_by=actor.user.id,
        **body.model_dump(),
    )
    try:
        with actor.session.begin_nested():
            actor.session.add(product)
    except IntegrityError as exc:
        raise AppError(409, "product_exists", "This ASIN is already in the catalog.") from exc
    identity.audit(actor.session, actor.org_id, actor.user.id, "catalog.product_added", body.asin)
    actor.session.refresh(product)
    return get_product(actor, body.asin)


class ProductPatch(BaseModel):
    """Only the fields sent are changed. A measure sent as null is cleared."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=500)
    brand: str | None = Field(default=None, max_length=120)
    category: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=2000)
    weight_lb: Measure | None = None
    length_in: Measure | None = None
    width_in: Measure | None = None
    height_in: Measure | None = None


def update_product(actor: OrgActor, asin: str, body: ProductPatch) -> ProductDetail:
    product = _find(actor, asin)
    for name in body.model_fields_set:
        value = getattr(body, name)
        if value is None and name not in MEASURES:
            continue
        setattr(product, name, value)
    actor.session.flush()
    actor.session.refresh(product)
    return get_product(actor, asin)


def delete_product(actor: OrgActor, asin: str) -> None:
    product = _find(actor, asin)
    actor.session.delete(product)
    identity.audit(actor.session, actor.org_id, actor.user.id, "catalog.product_deleted", asin)


class SnapshotIn(BaseModel):
    """Figures a person read off a listing or a report on a given day."""

    model_config = ConfigDict(extra="forbid")

    observed_on: date
    source_label: str = Field(default="Entered by hand", min_length=1, max_length=80)
    price: Annotated[Number, Field(ge=0, le=999999999, decimal_places=2)] | None = None
    rating: Annotated[Number, Field(ge=0, le=5, decimal_places=2)] | None = None
    review_count: int | None = Field(default=None, ge=0, le=2_000_000_000)
    bsr: int | None = Field(default=None, ge=1, le=2_000_000_000)
    monthly_sales: int | None = Field(default=None, ge=0, le=2_000_000_000)
    monthly_revenue: Annotated[Number, Field(ge=0, le=999999999, decimal_places=2)] | None = None
    seller_count: int | None = Field(default=None, ge=0, le=2_000_000_000)

    @model_validator(mode="after")
    def has_a_figure(self) -> Self:
        if all(getattr(self, name) is None for name in FIGURES):
            raise ValueError("give at least one figure")
        return self


def add_snapshot(actor: OrgActor, asin: str, body: SnapshotIn) -> ProductDetail:
    if body.observed_on > today():
        raise AppError(422, "invalid_request", "The date of the figures cannot be in the future.")
    product = _find(actor, asin)
    _upsert_snapshots(
        actor,
        [
            {
                "org_id": actor.org_id,
                "product_id": product.id,
                "source": "manual",
                "source_label": " ".join(body.source_label.split()),
                "import_id": None,
                "observed_on": body.observed_on,
                "created_by": actor.user.id,
                **{name: getattr(body, name) for name in FIGURES},
            }
        ],
    )
    recompute(actor, [product])
    actor.session.flush()
    actor.session.refresh(product)
    return get_product(actor, asin)


# --- Amazon, through the workspace's own seller account ------------------------------------

AMAZON_LABEL = "Amazon Selling Partner API"
_NOT_PUBLISHED = (
    "Amazon does not publish ratings, review counts or sales through this API, so those "
    "figures were not touched."
)


class RefreshOut(ProductDetail):
    # What was and was not read this time, in plain words.
    notes: list[str]


def refresh_from_amazon(actor: OrgActor, settings: Settings, asin: str) -> RefreshOut:
    """Reads the item from Amazon now and records what it says as today's reading.

    Name, brand, category, size and weight are replaced by Amazon's when it gives them.
    Price, rank and number of offers become a dated reading like any other, so they join
    the product's history and the newest figure still wins.
    """
    product = _find(actor, asin)
    reading = providers.amazon_reading(actor, settings, product.asin)
    item, offers = reading.item, reading.offers
    notes = list(reading.notes)

    for name in DETAILS:
        value = getattr(item, name)
        if value:
            setattr(product, name, value)
    for name in MEASURES:
        value = getattr(item, name)
        if value is not None:
            setattr(product, name, value)
    if item.measured == "item":
        notes.append(
            "Size and weight are of the bare item: Amazon gave none for the package, which is "
            "what fees are based on."
        )
    elif item.measured is None:
        notes.append("Amazon gave no size or weight for this item.")

    figures: dict[str, Any] = dict.fromkeys(FIGURES)
    figures["bsr"] = item.rank
    if item.rank is None:
        notes.append("Amazon gave no rank in a top-level category for this item.")
    elif item.rank_category:
        notes.append(f"The rank is in {item.rank_category}.")
    if offers is not None:
        figures["price"] = offers.price
        figures["seller_count"] = offers.offer_count
        if offers.price_basis == "buy_box":
            notes.append("The price is the Buy Box price for a new item, shipping included.")
        elif offers.price_basis == "lowest_offer":
            notes.append(
                "There was no Buy Box price: the price is the lowest new offer, shipping included."
            )
        else:
            notes.append("Amazon gave no price in US dollars for a new item.")
    notes.append(_NOT_PUBLISHED)

    if any(value is not None for value in figures.values()):
        _upsert_snapshots(
            actor,
            [
                {
                    "org_id": actor.org_id,
                    "product_id": product.id,
                    "source": "amazon_sp_api",
                    "source_label": AMAZON_LABEL,
                    "import_id": None,
                    "observed_on": today(),
                    "created_by": actor.user.id,
                    **figures,
                }
            ],
        )
    recompute(actor, [product])
    identity.audit(actor.session, actor.org_id, actor.user.id, "catalog.amazon_refreshed", asin)
    actor.session.flush()
    actor.session.refresh(product)
    detail = get_product(actor, asin)
    return RefreshOut(product=detail.product, history=detail.history, notes=notes)


class AmazonItem(BaseModel):
    asin: str
    title: str
    brand: str
    category: str
    rank: int | None
    rank_category: str
    in_catalog: bool


class AmazonSearchOut(BaseModel):
    source: providers.Source
    data_class: Literal["observed"]
    caveats: list[str]
    query: str
    total: int
    items: list[AmazonItem]


def amazon_search(actor: OrgActor, settings: Settings, words: str) -> AmazonSearchOut:
    found, source = providers.amazon_search(actor, settings, words)
    asins = [item.asin for item in found.items]
    held = set(
        actor.session.scalars(
            select(Product.asin).where(
                Product.org_id == actor.org_id,
                Product.marketplace == MARKETPLACE,
                Product.asin.in_(asins),
            )
        )
    )
    return AmazonSearchOut(
        source=source,
        data_class="observed",
        caveats=[
            "The first 20 matches in Amazon's own order. The count is how many items Amazon "
            "says match, not a measure of demand.",
            "A rank is shown only when Amazon gives one in a top-level category.",
        ],
        query=found.query,
        total=found.total,
        items=[
            AmazonItem(
                asin=item.asin,
                title=item.title,
                brand=item.brand,
                category=item.category,
                rank=item.rank,
                rank_category=item.rank_category,
                in_catalog=item.asin in held,
            )
            for item in found.items
        ],
    )


# --- watchlists --------------------------------------------------------------------------


class WatchlistIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=80)


class WatchlistOut(BaseModel):
    id: UUID
    name: str
    count: int
    created_at: datetime


def _watchlist(actor: OrgActor, watchlist_id: UUID) -> Watchlist:
    found = actor.session.scalar(
        select(Watchlist).where(Watchlist.org_id == actor.org_id, Watchlist.id == watchlist_id)
    )
    if found is None:
        raise not_found()
    return found


def _watchlist_out(actor: OrgActor, watchlist: Watchlist) -> WatchlistOut:
    count = actor.session.scalar(
        select(func.count())
        .select_from(WatchlistItem)
        .where(WatchlistItem.org_id == actor.org_id, WatchlistItem.watchlist_id == watchlist.id)
    )
    return WatchlistOut(
        id=watchlist.id,
        name=watchlist.name,
        count=count or 0,
        created_at=watchlist.created_at.astimezone(UTC),
    )


def list_watchlists(actor: OrgActor) -> list[WatchlistOut]:
    rows = actor.session.execute(
        select(Watchlist, func.count(WatchlistItem.product_id))
        .outerjoin(WatchlistItem, WatchlistItem.watchlist_id == Watchlist.id)
        .where(Watchlist.org_id == actor.org_id)
        .group_by(Watchlist.id)
        .order_by(Watchlist.name)
    )
    return [
        WatchlistOut(
            id=watchlist.id,
            name=watchlist.name,
            count=count,
            created_at=watchlist.created_at.astimezone(UTC),
        )
        for watchlist, count in rows
    ]


def _name_taken(exc: IntegrityError) -> AppError:
    return AppError(409, "name_taken", "A watchlist with this name already exists.")


def create_watchlist(actor: OrgActor, body: WatchlistIn) -> WatchlistOut:
    watchlist = Watchlist(
        org_id=actor.org_id, name=" ".join(body.name.split()), created_by=actor.user.id
    )
    try:
        with actor.session.begin_nested():
            actor.session.add(watchlist)
    except IntegrityError as exc:
        raise _name_taken(exc) from exc
    actor.session.refresh(watchlist)
    return _watchlist_out(actor, watchlist)


def rename_watchlist(actor: OrgActor, watchlist_id: UUID, body: WatchlistIn) -> WatchlistOut:
    watchlist = _watchlist(actor, watchlist_id)
    try:
        with actor.session.begin_nested():
            watchlist.name = " ".join(body.name.split())
            actor.session.flush()
    except IntegrityError as exc:
        raise _name_taken(exc) from exc
    return _watchlist_out(actor, watchlist)


def delete_watchlist(actor: OrgActor, watchlist_id: UUID) -> None:
    actor.session.delete(_watchlist(actor, watchlist_id))


def add_item(actor: OrgActor, watchlist_id: UUID, asin: str) -> WatchlistOut:
    watchlist, product = _watchlist(actor, watchlist_id), _find(actor, asin)
    actor.session.execute(
        insert(WatchlistItem)
        .values(
            org_id=actor.org_id,
            watchlist_id=watchlist.id,
            product_id=product.id,
            added_by=actor.user.id,
        )
        .on_conflict_do_nothing()
    )
    return _watchlist_out(actor, watchlist)


def remove_item(actor: OrgActor, watchlist_id: UUID, asin: str) -> WatchlistOut:
    watchlist, product = _watchlist(actor, watchlist_id), _find(actor, asin)
    actor.session.execute(
        delete(WatchlistItem).where(
            WatchlistItem.org_id == actor.org_id,
            WatchlistItem.watchlist_id == watchlist.id,
            WatchlistItem.product_id == product.id,
        )
    )
    return _watchlist_out(actor, watchlist)
