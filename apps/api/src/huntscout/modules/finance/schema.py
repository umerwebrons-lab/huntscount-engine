"""Inputs to the financial engine. Money and rates are strings on the wire."""

from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from huntscout.modules.finance.money import ZERO, DutyRate, Money, Number, Rate

Label = Annotated[str, Field(min_length=1, max_length=80)]
DutyKind = Literal["base", "section_301", "section_232", "ad_cvd", "reciprocal", "other"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class UnitCosts(Model):
    manufacturing: Money
    packaging: Money = ZERO
    # Part of packaging that is dutiable. None means all of it.
    packaging_dutiable: Money | None = None
    assists: Money = ZERO
    prep: Money = ZERO
    other_variable: Money = ZERO

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.packaging_dutiable is not None and self.packaging_dutiable > self.packaging:
            raise ValueError("packaging_dutiable cannot exceed packaging")
        return self


class Shipment(Model):
    """Costs per order (not per unit)."""

    freight_insurance: Money = ZERO
    freight: Money = ZERO
    insurance: Money = ZERO
    brokerage: Money = ZERO
    inspection: Money = ZERO
    drayage: Money = ZERO
    other: Money = ZERO
    # Customs fees as amounts. Left out, they are computed from `customs` when that is given.
    mpf: Money | None = None
    hmf: Money | None = None


class Customs(Model):
    """Rates from a tariff set, used when the fee amounts are not entered directly."""

    mpf_rate: Rate
    mpf_min: Money
    mpf_max: Money
    hmf_rate: Rate = ZERO
    transport: Literal["ocean", "air"] = "ocean"

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.mpf_min > self.mpf_max:
            raise ValueError("mpf_min cannot exceed mpf_max")
        return self


class DutyComponent(Model):
    kind: DutyKind
    label: Label
    rate: DutyRate


class Duty(Model):
    # Shorthand for a single base component.
    ad_valorem_rate: DutyRate | None = None
    components: tuple[DutyComponent, ...] = Field(default=(), max_length=12)
    specific_per_unit: Money = ZERO
    source: Annotated[str, Field(max_length=200)] = "user_assumption"

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.ad_valorem_rate is not None and self.components:
            raise ValueError("give ad_valorem_rate or components, not both")
        return self

    def stack(self) -> tuple[DutyComponent, ...]:
        if self.ad_valorem_rate is not None:
            return (DutyComponent(kind="base", label="Duty", rate=self.ad_valorem_rate),)
        return self.components


class ReferralTier(Model):
    # Upper price bound of the tier. None means no bound and must be the last tier.
    up_to: Money | None
    rate: Rate


class Amazon(Model):
    referral_rate: Rate | None = None
    referral_tiers: tuple[ReferralTier, ...] = Field(default=(), max_length=6)
    # "whole": the tier the price falls in applies to the whole price.
    # "portion": each tier's rate applies to the part of the price inside that tier.
    referral_tier_basis: Literal["whole", "portion"] = "portion"
    referral_min: Money = ZERO
    fulfilment_fee: Money = ZERO
    storage_per_unit: Money = ZERO
    inbound_per_unit: Money = ZERO
    other_per_unit: Money = ZERO
    source: Annotated[str, Field(max_length=200)] = "user_assumption"

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.referral_rate is not None and self.referral_tiers:
            raise ValueError("give referral_rate or referral_tiers, not both")
        bounds = [t.up_to for t in self.referral_tiers]
        if bounds:
            if bounds[-1] is not None or any(b is None for b in bounds[:-1]):
                raise ValueError("only the last referral tier may be unbounded, and it must be")
            finite = [b for b in bounds if b is not None]
            if finite != sorted(set(finite)):
                raise ValueError("referral tiers must be in rising order")
        return self


class Fbm(Model):
    pick_pack: Money = ZERO
    shipping: Money = ZERO
    storage_per_unit: Money = ZERO


class Returns(Model):
    rate: Rate = ZERO
    resellable_share: Rate = Decimal("0.5")
    processing_fee: Money = ZERO
    # Amazon keeps the lesser of this cap and this share of the referral fee on a refund.
    admin_cap: Money = Decimal("5.00")
    admin_share: Rate = Decimal("0.20")


class Ads(Model):
    tacos: Rate | None = None
    acos: Rate | None = None
    ad_share: Rate | None = None

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.tacos is not None and (self.acos is not None or self.ad_share is not None):
            raise ValueError("give tacos, or acos with ad_share")
        if (self.acos is None) != (self.ad_share is None):
            raise ValueError("acos and ad_share go together")
        return self

    def effective_tacos(self) -> Decimal:
        if self.tacos is not None:
            return self.tacos
        if self.acos is not None and self.ad_share is not None:
            return self.acos * self.ad_share
        return ZERO


class Period(Model):
    """Volume and overheads for one period (a month unless the caller says otherwise)."""

    units: Annotated[Number, Field(ge=0)]
    fixed_operating: Money = ZERO
    launch_amortisation: Money = ZERO
    interest: Money = ZERO
    income_tax_rate: Rate = ZERO


class CalcInput(Model):
    fulfilment: Literal["FBA", "FBM"] = "FBA"
    price: Annotated[Number, Field(gt=0)]
    order_qty: Annotated[int, Field(ge=1, le=10_000_000)]
    unit: UnitCosts
    shipment: Shipment = Shipment()
    customs: Customs | None = None
    duty: Duty = Duty()
    amazon: Amazon = Amazon()
    fbm: Fbm = Fbm()
    returns: Returns = Returns()
    ads: Ads = Ads()
    period: Period | None = None
    launch_fixed: Money = ZERO
    fee_table_version: Annotated[str, Field(max_length=80)] | None = None
    tariff_set_version: Annotated[str, Field(max_length=80)] | None = None


class Drivers(Model):
    """Changes applied to a base case. Percentages are fractions; points are added to a rate."""

    price_pct: Annotated[Number, Field(ge=-1, le=10)] = ZERO
    volume_pct: Annotated[Number, Field(ge=-1, le=10)] = ZERO
    manufacturing_pct: Annotated[Number, Field(ge=-1, le=10)] = ZERO
    freight_pct: Annotated[Number, Field(ge=-1, le=10)] = ZERO
    tacos_points: Annotated[Number, Field(ge=-1, le=1)] = ZERO
    duty_points: Annotated[Number, Field(ge=-10, le=10)] = ZERO
    return_points: Annotated[Number, Field(ge=-1, le=1)] = ZERO


DriverName = Literal[
    "price_pct",
    "volume_pct",
    "manufacturing_pct",
    "freight_pct",
    "tacos_points",
    "duty_points",
    "return_points",
]


class ScenarioSet(Model):
    conservative: Drivers = Drivers(
        price_pct=Decimal("-0.10"),
        volume_pct=Decimal("-0.35"),
        manufacturing_pct=Decimal("0.08"),
        freight_pct=Decimal("0.30"),
        tacos_points=Decimal("0.05"),
        duty_points=Decimal("0.10"),
        return_points=Decimal("0.03"),
    )
    base: Drivers = Drivers()
    optimistic: Drivers = Drivers(
        price_pct=Decimal("0.05"),
        volume_pct=Decimal("0.20"),
        manufacturing_pct=Decimal("-0.03"),
        freight_pct=Decimal("-0.10"),
        tacos_points=Decimal("-0.02"),
        return_points=Decimal("-0.01"),
    )
