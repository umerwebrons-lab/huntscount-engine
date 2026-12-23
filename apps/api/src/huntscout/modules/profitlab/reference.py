"""Fee and tariff tables owned by a workspace, and fee lookups against the ones in force."""

import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from functools import lru_cache
from importlib import resources
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import case, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from huntscout.core.errors import AppError, not_found
from huntscout.modules.finance import fees
from huntscout.modules.finance.engine import referral_fee
from huntscout.modules.finance.money import ONE, Number, money2, money4, rate4
from huntscout.modules.finance.present import WarningOut
from huntscout.modules.finance.schema import Amazon
from huntscout.modules.identity import service as identity
from huntscout.modules.identity.deps import OrgActor
from huntscout.modules.profitlab.models import ReferenceTable

Kind = Literal["fba_fulfilment", "referral", "storage", "tariff_set"]
STALE_AFTER_DAYS = 30


def today() -> date:
    return datetime.now(UTC).date()


class TableIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Kind
    marketplace: Literal["US"] = "US"
    name: Annotated[str, Field(min_length=1, max_length=120)]
    version: Annotated[str, Field(pattern=r"^[A-Za-z0-9._-]{1,40}$")]
    effective_from: date
    effective_to: date | None = None
    # A table without a source cannot be checked, so one is required.
    source_url: Annotated[str, Field(pattern=r"^https://\S+$", max_length=500)]
    note: Annotated[str, Field(max_length=1000)] = ""
    data: dict[str, Any]

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("effective_to is before effective_from")
        # Stored in the validated, normalised form so that lookups never re-check shape.
        self.data = fees.TABLE_MODELS[self.kind].model_validate(self.data).model_dump(mode="json")
        return self


class TableRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kind: Kind
    name: str
    version: str
    status: Literal["draft", "verified", "retired"]
    effective_from: date
    effective_to: date | None
    source_url: str
    verified_at: datetime | None


class TableOut(TableRef):
    marketplace: str
    note: str
    created_at: datetime


class TableDetail(TableOut):
    data: dict[str, Any]


class TemplateOut(BaseModel):
    slug: str
    kind: Kind
    name: str
    version: str
    effective_from: date
    effective_to: date | None
    source_url: str
    note: str


@lru_cache
def templates() -> dict[str, TableIn]:
    """Draft tables shipped with the product. Each was transcribed from the page it names."""
    found = {}
    folder = resources.files("huntscout.modules.profitlab") / "templates"
    for entry in sorted(folder.iterdir(), key=lambda e: e.name):
        if entry.name.endswith(".json"):
            found[entry.name.removesuffix(".json")] = TableIn.model_validate(
                json.loads(entry.read_text(encoding="utf-8"))
            )
    return found


def template_list() -> list[TemplateOut]:
    return [
        TemplateOut(slug=slug, **table.model_dump(exclude={"data", "marketplace"}))
        for slug, table in templates().items()
    ]


def _get(actor: OrgActor, table_id: UUID, *, lock: bool = False) -> ReferenceTable:
    query = select(ReferenceTable).where(
        ReferenceTable.id == table_id, ReferenceTable.org_id == actor.org_id
    )
    table = actor.session.scalar(query.with_for_update() if lock else query)
    if table is None:
        raise not_found()
    return table


def get(actor: OrgActor, table_id: UUID) -> ReferenceTable:
    return _get(actor, table_id)


def list_tables(actor: OrgActor, kind: Kind | None) -> list[ReferenceTable]:
    query = select(ReferenceTable).where(ReferenceTable.org_id == actor.org_id)
    if kind:
        query = query.where(ReferenceTable.kind == kind)
    return list(
        actor.session.scalars(
            query.order_by(ReferenceTable.kind, ReferenceTable.effective_from.desc())
        )
    )


def _conflict() -> AppError:
    return AppError(409, "version_exists", "A table of this kind and version already exists.")


def create(actor: OrgActor, body: TableIn) -> ReferenceTable:
    table = ReferenceTable(org_id=actor.org_id, created_by=actor.user.id, **body.model_dump())
    try:
        with actor.session.begin_nested():
            actor.session.add(table)
            actor.session.flush()
    except IntegrityError as exc:
        raise _conflict() from exc
    identity.audit(
        actor.session, actor.org_id, actor.user.id, "reference_table.created", str(table.id)
    )
    return table


def import_template(actor: OrgActor, slug: str) -> ReferenceTable:
    template = templates().get(slug)
    if template is None:
        raise not_found()
    return create(actor, template)


def _draft(actor: OrgActor, table_id: UUID) -> ReferenceTable:
    table = _get(actor, table_id, lock=True)
    if table.status != "draft":
        raise AppError(
            409, "not_a_draft", "A confirmed table cannot be changed. Add a new version instead."
        )
    return table


def update(actor: OrgActor, table_id: UUID, body: TableIn) -> ReferenceTable:
    table = _draft(actor, table_id)
    if body.kind != table.kind:
        raise AppError(409, "kind_fixed", "The kind of a table cannot be changed.")
    try:
        with actor.session.begin_nested():
            for name, value in body.model_dump().items():
                setattr(table, name, value)
            actor.session.flush()
    except IntegrityError as exc:
        raise _conflict() from exc
    identity.audit(
        actor.session, actor.org_id, actor.user.id, "reference_table.updated", str(table.id)
    )
    return table


def verify(actor: OrgActor, table_id: UUID) -> ReferenceTable:
    """Records that this person checked the table against its source."""
    table = _draft(actor, table_id)
    table.status = "verified"
    table.verified_by = actor.user.id
    table.verified_at = datetime.now(UTC)
    identity.audit(
        actor.session,
        actor.org_id,
        actor.user.id,
        "reference_table.verified",
        str(table.id),
        {"source_url": table.source_url, "version": table.version},
    )
    return table


def retire(actor: OrgActor, table_id: UUID) -> ReferenceTable:
    table = _get(actor, table_id, lock=True)
    if table.status != "verified":
        raise AppError(409, "not_verified", "Only a confirmed table can be retired.")
    table.status = "retired"
    identity.audit(
        actor.session, actor.org_id, actor.user.id, "reference_table.retired", str(table.id)
    )
    return table


def delete(actor: OrgActor, table_id: UUID) -> None:
    table = _draft(actor, table_id)
    identity.audit(
        actor.session, actor.org_id, actor.user.id, "reference_table.deleted", str(table.id)
    )
    actor.session.delete(table)


def active(session: Session, org_id: UUID, kind: Kind, as_of: date) -> ReferenceTable | None:
    """The table in force on a date: a confirmed one first, otherwise a draft."""
    return session.scalar(
        select(ReferenceTable)
        .where(
            ReferenceTable.org_id == org_id,
            ReferenceTable.kind == kind,
            ReferenceTable.status.in_(("verified", "draft")),
            ReferenceTable.effective_from <= as_of,
            (ReferenceTable.effective_to.is_(None)) | (ReferenceTable.effective_to >= as_of),
        )
        .order_by(
            case((ReferenceTable.status == "verified", 0), else_=1),
            ReferenceTable.effective_from.desc(),
            ReferenceTable.created_at.desc(),
        )
        .limit(1)
    )


def data_class(table: ReferenceTable) -> str:
    return "observed" if table.status == "verified" else "assumption"


def describe(table: ReferenceTable) -> str:
    """How a table is named where one of its values is cited."""
    state = "confirmed" if table.status == "verified" else "draft, not confirmed"
    return f"Reference table: {table.name}, version {table.version} ({state})"


def table_warnings(table: ReferenceTable) -> list[WarningOut]:
    if table.status == "draft":
        return [
            WarningOut(
                code="table_unconfirmed",
                message=(
                    f"{table.name} has not been confirmed against its source. "
                    "Treat values from it as assumptions."
                ),
            )
        ]
    age = (datetime.now(UTC) - (table.verified_at or datetime.now(UTC))).days
    if age > STALE_AFTER_DAYS:
        return [
            WarningOut(
                code="table_stale",
                message=f"{table.name} was last confirmed {age} days ago. Check it again.",
            )
        ]
    return []


MISSING = "No {what} table covers {as_of}. Import or enter one under Reference data."


class FeesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    package: fees.Package
    price: Annotated[Number, Field(gt=0)]
    category: fees.Key | None = None
    product_type: fees.Key = "standard"
    as_of: date | None = None
    # Average time one unit spends in storage, in months, charged at the rate for `as_of`.
    months_stored: Annotated[Number, Field(ge=0, le=36)] = ONE


class FulfilmentOut(BaseModel):
    fee: str
    size_tier: str
    size_tier_label: str
    storage_class: str
    shipping_weight_lb: str
    dimensional_weight_lb: str
    data_class: str
    table: TableRef


class TierOut(BaseModel):
    up_to: str | None
    rate: str


class ReferralOut(BaseModel):
    fee: str
    category: str
    category_label: str
    tiers: list[TierOut]
    tier_basis: Literal["whole", "portion"]
    minimum: str
    data_class: str
    table: TableRef


class StorageOut(BaseModel):
    per_unit: str
    cubic_feet: str
    rate_per_cubic_foot: str
    months_stored: str
    data_class: str
    table: TableRef


class FeesOut(BaseModel):
    as_of: date
    fulfilment: FulfilmentOut | None = None
    fulfilment_unavailable: str | None = None
    referral: ReferralOut | None = None
    referral_unavailable: str | None = None
    storage: StorageOut | None = None
    storage_unavailable: str | None = None
    warnings: list[WarningOut] = []


def _load[T: BaseModel](model: type[T], table: ReferenceTable) -> T:
    try:
        return model.model_validate(table.data)
    except ValidationError as exc:  # stored data is validated on write; this is a safeguard
        raise AppError(500, "table_invalid", f"{table.name} is not readable.") from exc


@dataclass(frozen=True)
class Found:
    """What the tables in force say about one item. A part with no table or row is None."""

    as_of: date
    fulfilment: fees.FulfilmentFee | None
    fulfilment_table: ReferenceTable | None
    fulfilment_unavailable: str | None
    referral: fees.ReferralCategory | None
    referral_fee: Decimal | None
    referral_table: ReferenceTable | None
    referral_unavailable: str | None
    storage_per_unit: Decimal | None
    storage_table: ReferenceTable | None
    storage_unavailable: str | None

    def tables(self) -> list[ReferenceTable]:
        """The tables a value was actually taken from, each once."""
        used = (self.fulfilment_table, self.referral_table, self.storage_table)
        seen: dict[UUID, ReferenceTable] = {t.id: t for t in used if t is not None}
        return list(seen.values())


class FeeBook:
    """The workspace's fee tables in force on one date: read once, then asked many times."""

    def __init__(self, actor: OrgActor, as_of: date | None = None) -> None:
        self.as_of = as_of or today()
        session, org_id = actor.session, actor.org_id
        self._fulfilment_row = active(session, org_id, "fba_fulfilment", self.as_of)
        self._referral_row = active(session, org_id, "referral", self.as_of)
        self._storage_row = active(session, org_id, "storage", self.as_of)
        self._fulfilment = (
            None
            if self._fulfilment_row is None
            else _load(fees.FulfilmentTable, self._fulfilment_row)
        )
        self._referral = (
            None if self._referral_row is None else _load(fees.ReferralTable, self._referral_row)
        )
        self._storage = (
            None if self._storage_row is None else _load(fees.StorageTable, self._storage_row)
        )

    @property
    def missing(self) -> list[str]:
        """The kinds of table that nothing covers on this date."""
        rows = (
            ("fulfilment fee", self._fulfilment_row),
            ("referral fee", self._referral_row),
            ("storage fee", self._storage_row),
        )
        return [what for what, row in rows if row is None]

    def referral_categories(self) -> list[tuple[str, str]]:
        """Key and label of every category of the referral table in force."""
        if self._referral is None:
            return []
        return [(category.key, category.label) for category in self._referral.categories]

    def find(
        self,
        package: fees.Package,
        price: Decimal,
        category: str | None,
        product_type: str = "standard",
        months_stored: Decimal = ONE,
    ) -> Found:
        storage_class = "standard"

        fulfilment: fees.FulfilmentFee | None = None
        fulfilment_unavailable: str | None = None
        if self._fulfilment is None:
            fulfilment_unavailable = MISSING.format(what="fulfilment fee", as_of=self.as_of)
        else:
            try:
                fulfilment = fees.fulfilment_fee(self._fulfilment, package, price, product_type)
            except fees.NoRate as exc:
                fulfilment_unavailable = str(exc)
            else:
                storage_class = fulfilment.storage_class

        referral: fees.ReferralCategory | None = None
        referral_amount: Decimal | None = None
        referral_unavailable: str | None = None
        if category is None:
            referral_unavailable = "Choose a fee category to look up the referral fee."
        elif self._referral is None:
            referral_unavailable = MISSING.format(what="referral fee", as_of=self.as_of)
        else:
            try:
                referral = fees.referral_category(self._referral, category)
            except fees.NoRate as exc:
                referral_unavailable = str(exc)
            else:
                rule = Amazon(
                    referral_tiers=referral.tiers,
                    referral_tier_basis=referral.tier_basis,
                    referral_min=referral.minimum,
                )
                referral_amount = max(referral_fee(price, rule), referral.minimum)

        storage: Decimal | None = None
        storage_unavailable: str | None = None
        if self._storage is None:
            storage_unavailable = MISSING.format(what="storage fee", as_of=self.as_of)
        else:
            try:
                storage = fees.storage_per_unit(
                    self._storage, package, storage_class, {self.as_of.month: months_stored}
                )
            except fees.NoRate as exc:
                storage_unavailable = str(exc)

        return Found(
            as_of=self.as_of,
            fulfilment=fulfilment,
            fulfilment_table=None if fulfilment is None else self._fulfilment_row,
            fulfilment_unavailable=fulfilment_unavailable,
            referral=referral,
            referral_fee=referral_amount,
            referral_table=None if referral is None else self._referral_row,
            referral_unavailable=referral_unavailable,
            storage_per_unit=storage,
            storage_table=None if storage is None else self._storage_row,
            storage_unavailable=storage_unavailable,
        )


def estimate_fees(actor: OrgActor, body: FeesIn) -> FeesOut:
    """Looks fees up in the workspace's tables. A fee with no table or row stays missing."""
    found = FeeBook(actor, body.as_of).find(
        body.package, body.price, body.category, body.product_type, body.months_stored
    )
    out = FeesOut(
        as_of=found.as_of,
        fulfilment_unavailable=found.fulfilment_unavailable,
        referral_unavailable=found.referral_unavailable,
        storage_unavailable=found.storage_unavailable,
    )
    if found.fulfilment is not None and found.fulfilment_table is not None:
        out.fulfilment = FulfilmentOut(
            fee=money4(found.fulfilment.fee),
            size_tier=found.fulfilment.size_tier,
            size_tier_label=found.fulfilment.size_tier_label,
            storage_class=found.fulfilment.storage_class,
            shipping_weight_lb=money4(found.fulfilment.shipping_weight_lb),
            dimensional_weight_lb=money4(found.fulfilment.dimensional_weight_lb),
            data_class=data_class(found.fulfilment_table),
            table=TableRef.model_validate(found.fulfilment_table),
        )
    if (
        found.referral is not None
        and found.referral_fee is not None
        and found.referral_table is not None
    ):
        out.referral = ReferralOut(
            fee=money4(found.referral_fee),
            category=found.referral.key,
            category_label=found.referral.label,
            tiers=[
                TierOut(up_to=None if t.up_to is None else money2(t.up_to), rate=rate4(t.rate))
                for t in found.referral.tiers
            ],
            tier_basis=found.referral.tier_basis,
            minimum=money2(found.referral.minimum),
            data_class=data_class(found.referral_table),
            table=TableRef.model_validate(found.referral_table),
        )
    if found.storage_per_unit is not None and found.storage_table is not None:
        cubic_feet = body.package.cubic_feet()
        monthly = (
            found.storage_per_unit / (cubic_feet * body.months_stored)
            if body.months_stored
            else None
        )
        out.storage = StorageOut(
            per_unit=money4(found.storage_per_unit),
            cubic_feet=money4(cubic_feet),
            rate_per_cubic_foot="" if monthly is None else money4(monthly),
            months_stored=money2(body.months_stored),
            data_class=data_class(found.storage_table),
            table=TableRef.model_validate(found.storage_table),
        )
    for table in found.tables():
        out.warnings.extend(table_warnings(table))
    return out


class OptionOut(BaseModel):
    key: str
    label: str


class ProgrammeOut(BaseModel):
    key: str
    label: str
    kind: str
    rate: str
    countries: list[str]
    note: str


class CustomsOut(BaseModel):
    mpf_rate: str
    mpf_min: str
    mpf_max: str
    hmf_rate: str
    programmes: list[ProgrammeOut]
    data_class: str
    table: TableRef


class ReferenceOut(BaseModel):
    """What the Profit Lab can look up today, and from which tables."""

    as_of: date
    categories: list[OptionOut] = []
    product_types: list[str] = []
    tables: list[TableRef] = []
    customs: CustomsOut | None = None
    templates_available: int = 0
    warnings: list[WarningOut] = []


def reference(actor: OrgActor, as_of: date | None) -> ReferenceOut:
    as_of = as_of or today()
    out = ReferenceOut(as_of=as_of)
    in_force: list[ReferenceTable] = []
    for kind in ("fba_fulfilment", "referral", "storage", "tariff_set"):
        table = active(actor.session, actor.org_id, kind, as_of)
        if table is None:
            continue
        in_force.append(table)
        if kind == "referral":
            out.categories = [
                OptionOut(key=c.key, label=c.label)
                for c in _load(fees.ReferralTable, table).categories
            ]
        elif kind == "fba_fulfilment":
            rates = _load(fees.FulfilmentTable, table).rates
            out.product_types = sorted({rate.product_type for rate in rates})
        elif kind == "tariff_set":
            tariff = _load(fees.TariffSet, table)
            out.customs = CustomsOut(
                mpf_rate=str(tariff.mpf_rate),
                mpf_min=money2(tariff.mpf_min),
                mpf_max=money2(tariff.mpf_max),
                hmf_rate=str(tariff.hmf_rate),
                programmes=[
                    ProgrammeOut(
                        key=p.key,
                        label=p.label,
                        kind=p.kind,
                        rate=str(p.rate),
                        countries=list(p.countries),
                        note=p.note,
                    )
                    for p in tariff.programmes
                ],
                data_class=data_class(table),
                table=TableRef.model_validate(table),
            )
    out.tables = [TableRef.model_validate(t) for t in in_force]
    for table in in_force:
        out.warnings.extend(table_warnings(table))
    if not in_force:
        owned = actor.session.scalar(
            select(ReferenceTable.id).where(ReferenceTable.org_id == actor.org_id).limit(1)
        )
        out.templates_available = 0 if owned else len(templates())
    return out
