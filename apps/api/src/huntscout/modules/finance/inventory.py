"""Safety stock, reorder point, cover and turnover."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated, Self

from pydantic import Field, model_validator

from huntscout.modules.finance.money import ONE, Money, Number, exact
from huntscout.modules.finance.schema import Model

Quantity = Annotated[Number, Field(ge=0)]

# Acklam's rational approximation of the inverse normal distribution (relative error 1.2e-9).
_A = [
    Decimal(x)
    for x in (
        "-39.69683028665376",
        "220.9460984245205",
        "-275.9285104469687",
        "138.3577518672690",
        "-30.66479806614716",
        "2.506628277459239",
    )
]
_B = [
    Decimal(x)
    for x in (
        "-54.47609879822406",
        "161.5858368580409",
        "-155.6989798598866",
        "66.80131188771972",
        "-13.28068155288572",
    )
]
_C = [
    Decimal(x)
    for x in (
        "-0.007784894002430293",
        "-0.3223964580411365",
        "-2.400758277161838",
        "-2.549732539343734",
        "4.374664141464968",
        "2.938163982698783",
    )
]
_D = [
    Decimal(x)
    for x in (
        "0.007784695709041462",
        "0.3224671290700398",
        "2.445134137142996",
        "3.754408661907416",
    )
]
_LOW = Decimal("0.02425")


def _poly(coefficients: list[Decimal], x: Decimal) -> Decimal:
    total = Decimal(0)
    for c in coefficients:
        total = total * x + c
    return total


@exact
def z_score(service_level: Decimal) -> Decimal:
    """Standard normal quantile for a probability strictly between 0 and 1."""
    p = service_level
    if not 0 < p < 1:
        raise ValueError("service level must be between 0 and 1")
    if p < _LOW:
        q = (-2 * p.ln()).sqrt()
        return _poly(_C, q) / (_poly(_D, q) * q + 1)
    if p > 1 - _LOW:
        q = (-2 * (1 - p).ln()).sqrt()
        return -_poly(_C, q) / (_poly(_D, q) * q + 1)
    q = p - Decimal("0.5")
    r = q * q
    return _poly(_A, r) * q / (_poly(_B, r) * r + 1)


class InventoryInput(Model):
    daily_demand: Quantity
    demand_std: Quantity = Decimal(0)
    lead_time_days: Quantity
    lead_time_std: Quantity = Decimal(0)
    # Give a service level (chance of not running out during the lead time) or z directly.
    service_level: Annotated[Number, Field(ge=Decimal("0.5"), le=Decimal("0.9999"))] | None = None
    z: Annotated[Number, Field(ge=0, le=6)] | None = None
    available_units: Quantity | None = None
    annual_cogs: Money | None = None
    average_inventory_cost: Money | None = None

    @model_validator(mode="after")
    def check(self) -> Self:
        if (self.service_level is None) == (self.z is None):
            raise ValueError("give service_level or z, not both")
        return self


@dataclass(frozen=True)
class InventoryResult:
    z: Decimal
    safety_stock: Decimal
    reorder_point: Decimal
    days_of_cover: Decimal | None
    turnover: Decimal | None


@exact
def plan(inp: InventoryInput) -> InventoryResult:
    z = inp.z if inp.z is not None else z_score(inp.service_level or ONE / 2)
    variance = inp.lead_time_days * inp.demand_std**2 + inp.daily_demand**2 * inp.lead_time_std**2
    safety = z * variance.sqrt()
    cover = None
    if inp.available_units is not None and inp.daily_demand > 0:
        cover = inp.available_units / inp.daily_demand
    turnover = None
    if inp.annual_cogs is not None and inp.average_inventory_cost:
        turnover = inp.annual_cogs / inp.average_inventory_cost
    return InventoryResult(
        z=z,
        safety_stock=safety,
        reorder_point=inp.daily_demand * inp.lead_time_days + safety,
        days_of_cover=cover,
        turnover=turnover,
    )
