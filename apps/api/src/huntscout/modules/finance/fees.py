"""Fee and tariff tables as data, and lookups against them.

Nothing here knows a real fee. Tables are entered from official pages with a source URL and
effective dates (docs/09-financial-spec.md), and these functions only read them.
"""

from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from huntscout.modules.finance.money import ZERO, Money, Number, Rate, exact
from huntscout.modules.finance.schema import Label, Model, ReferralTier

Key = Annotated[str, Field(pattern=r"^[a-z0-9_]{1,40}$")]
Positive = Annotated[Number, Field(gt=0)]
_CUBIC_INCHES_PER_FOOT = Decimal(1728)


class SizeTier(Model):
    key: Key
    label: Label
    max_weight_lb: Positive | None = None
    max_longest_in: Positive | None = None
    max_median_in: Positive | None = None
    max_shortest_in: Positive | None = None
    max_length_girth_in: Positive | None = None
    # Which weight is checked against max_weight_lb and used to pick the rate.
    weight_basis: Literal["unit", "greater_of_unit_and_dimensional"] = "unit"
    # Minimum width and height assumed when computing this tier's dimensional weight.
    dimensional_min_side_in: Money = ZERO
    storage_class: Key = "standard"


class FulfilmentRate(Model):
    size_tier: Key
    product_type: Key = "standard"
    # Price band. `from` and `up_to` include the bound; `above` and `below` do not.
    price_from: Money | None = None
    price_above: Money | None = None
    price_up_to: Money | None = None
    price_below: Money | None = None
    weight_max_lb: Positive | None = None
    fee: Money
    # Above `increment_above_lb`, add `increment_fee` per started `increment_lb`.
    increment_fee: Money = ZERO
    increment_lb: Positive | None = None
    increment_above_lb: Money = ZERO

    @model_validator(mode="after")
    def check(self) -> Self:
        if self.increment_fee and self.increment_lb is None:
            raise ValueError("increment_fee needs increment_lb")
        return self


class FulfilmentTable(Model):
    dimensional_divisor: Positive
    # A surcharge on every fee in the table, as a share of the fee (a fuel surcharge).
    surcharge_rate: Rate = ZERO
    # Tiers are tried in order; the first one the item fits is its tier.
    size_tiers: tuple[SizeTier, ...] = Field(min_length=1, max_length=20)
    rates: tuple[FulfilmentRate, ...] = Field(min_length=1, max_length=600)

    @model_validator(mode="after")
    def check(self) -> Self:
        keys = {tier.key for tier in self.size_tiers}
        if len(keys) != len(self.size_tiers):
            raise ValueError("size tier keys must be unique")
        unknown = {rate.size_tier for rate in self.rates} - keys
        if unknown:
            raise ValueError(f"rates name unknown size tiers: {sorted(unknown)}")
        return self


class ReferralCategory(Model):
    key: Key
    label: Label
    tiers: tuple[ReferralTier, ...] = Field(min_length=1, max_length=6)
    tier_basis: Literal["whole", "portion"] = "portion"
    minimum: Money = ZERO


class ReferralTable(Model):
    categories: tuple[ReferralCategory, ...] = Field(min_length=1, max_length=120)


class StorageRate(Model):
    storage_class: Key = "standard"
    months: tuple[Annotated[int, Field(ge=1, le=12)], ...] = Field(min_length=1)
    per_cubic_foot: Money


class AgedSurcharge(Model):
    min_days: Annotated[int, Field(ge=0)]
    max_days: Annotated[int, Field(ge=0)] | None = None
    per_cubic_foot: Money


class StorageTable(Model):
    rates: tuple[StorageRate, ...] = Field(min_length=1, max_length=48)
    aged_surcharges: tuple[AgedSurcharge, ...] = Field(default=(), max_length=24)


class DutyProgramme(Model):
    key: Key
    label: Label
    kind: Literal["base", "section_301", "section_232", "ad_cvd", "reciprocal", "other"]
    rate: Annotated[Number, Field(ge=0, le=10)]
    # ISO country codes of origin the programme applies to. Empty means all origins.
    countries: tuple[Annotated[str, Field(pattern=r"^[A-Z]{2}$")], ...] = ()
    note: Annotated[str, Field(max_length=300)] = ""


class TariffSet(Model):
    mpf_rate: Rate
    mpf_min: Money
    mpf_max: Money
    hmf_rate: Rate
    programmes: tuple[DutyProgramme, ...] = Field(default=(), max_length=60)


TABLE_MODELS: dict[str, type[Model]] = {
    "fba_fulfilment": FulfilmentTable,
    "referral": ReferralTable,
    "storage": StorageTable,
    "tariff_set": TariffSet,
}


class Package(Model):
    """One sellable unit as packaged: three sides in inches and weight in pounds."""

    length_in: Positive
    width_in: Positive
    height_in: Positive
    weight_lb: Positive

    def sides(self) -> tuple[Decimal, Decimal, Decimal]:
        shortest, median, longest = sorted((self.length_in, self.width_in, self.height_in))
        return longest, median, shortest

    def cubic_feet(self) -> Decimal:
        return self.length_in * self.width_in * self.height_in / _CUBIC_INCHES_PER_FOOT


@dataclass(frozen=True)
class FulfilmentFee:
    size_tier: str
    size_tier_label: str
    storage_class: str
    dimensional_weight_lb: Decimal
    shipping_weight_lb: Decimal
    fee: Decimal


class NoRate(Exception):
    """The table has no row for this item; the caller must show the fee as missing."""


@exact
def dimensional_weight(table: FulfilmentTable, tier: SizeTier, package: Package) -> Decimal:
    longest, median, shortest = package.sides()
    floor = tier.dimensional_min_side_in
    return longest * max(median, floor) * max(shortest, floor) / table.dimensional_divisor


def _weight(table: FulfilmentTable, tier: SizeTier, package: Package) -> Decimal:
    if tier.weight_basis == "unit":
        return package.weight_lb
    return max(package.weight_lb, dimensional_weight(table, tier, package))


def _fits(table: FulfilmentTable, tier: SizeTier, package: Package) -> bool:
    longest, median, shortest = package.sides()
    weight = _weight(table, tier, package)
    girth = longest + 2 * (median + shortest)
    limits = (
        (tier.max_weight_lb, weight),
        (tier.max_longest_in, longest),
        (tier.max_median_in, median),
        (tier.max_shortest_in, shortest),
        (tier.max_length_girth_in, girth),
    )
    return all(limit is None or value <= limit for limit, value in limits)


def _in_band(rate: FulfilmentRate, price: Decimal) -> bool:
    return (
        (rate.price_from is None or price >= rate.price_from)
        and (rate.price_above is None or price > rate.price_above)
        and (rate.price_up_to is None or price <= rate.price_up_to)
        and (rate.price_below is None or price < rate.price_below)
    )


@exact
def fulfilment_fee(
    table: FulfilmentTable, package: Package, price: Decimal, product_type: str = "standard"
) -> FulfilmentFee:
    tier = next((t for t in table.size_tiers if _fits(table, t, package)), None)
    if tier is None:
        raise NoRate("The item is larger than every size tier in the fee table.")
    dimensional = dimensional_weight(table, tier, package)
    weight = _weight(table, tier, package)
    for rate in table.rates:
        if rate.size_tier != tier.key or rate.product_type != product_type:
            continue
        if not _in_band(rate, price):
            continue
        if rate.weight_max_lb is not None and weight > rate.weight_max_lb:
            continue
        fee = rate.fee
        if rate.increment_lb is not None and weight > rate.increment_above_lb:
            steps = ((weight - rate.increment_above_lb) / rate.increment_lb).to_integral_value(
                rounding=ROUND_CEILING
            )
            fee += steps * rate.increment_fee
        fee *= 1 + table.surcharge_rate
        return FulfilmentFee(tier.key, tier.label, tier.storage_class, dimensional, weight, fee)
    raise NoRate(
        f"The fee table has no {product_type} rate for {tier.label} at this weight and price."
    )


def referral_category(table: ReferralTable, key: str) -> ReferralCategory:
    for category in table.categories:
        if category.key == key:
            return category
    raise NoRate("The referral table has no such category.")


@exact
def storage_per_unit(
    table: StorageTable,
    package: Package,
    storage_class: str,
    months_by_calendar_month: dict[int, Decimal],
) -> Decimal:
    """Storage for one unit: cubic feet times the monthly rate, for the months it is stored.

    `months_by_calendar_month` maps a calendar month (1 to 12) to the time stored in it.
    """
    total = ZERO
    for month, stored in months_by_calendar_month.items():
        rate = next(
            (
                r.per_cubic_foot
                for r in table.rates
                if r.storage_class == storage_class and month in r.months
            ),
            None,
        )
        if rate is None:
            raise NoRate(f"The storage table has no {storage_class} rate for month {month}.")
        total += package.cubic_feet() * rate * stored
    return total
