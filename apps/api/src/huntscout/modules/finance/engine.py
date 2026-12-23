"""Unit economics: landed cost, Amazon costs, returns, advertising and profit levels.

Formulas are specified in docs/09-financial-spec.md. Values stay unrounded Decimals here.
"""

from dataclasses import dataclass
from decimal import Decimal

from huntscout.modules.finance.money import ZERO, ceil_units, clamp, exact
from huntscout.modules.finance.schema import Amazon, CalcInput


@dataclass(frozen=True)
class Line:
    """One per-unit item of the cost waterfall. Costs are negative."""

    key: str
    label: str
    group: str
    amount: Decimal


@dataclass(frozen=True)
class PeriodResult:
    units: Decimal
    revenue: Decimal
    contribution: Decimal
    operating_profit: Decimal
    income_tax: Decimal
    net_profit: Decimal


@dataclass(frozen=True)
class UnitResult:
    price: Decimal
    dutiable_value: Decimal
    duty: Decimal
    mpf: Decimal
    hmf: Decimal
    shipment_per_unit: Decimal
    landed: Decimal
    referral: Decimal
    fulfilment: Decimal
    storage: Decimal
    inbound: Decimal
    other_fees: Decimal
    referral_refund: Decimal
    return_loss: Decimal
    other_variable: Decimal
    cm1: Decimal
    tacos: Decimal
    ad: Decimal
    cm2: Decimal
    margin_after_ad: Decimal
    breakeven_tacos: Decimal
    # None where the ratio is undefined; never a made-up number.
    unit_roi: Decimal | None
    breakeven_units: int | None
    order_cost: Decimal
    period: PeriodResult | None
    lines: tuple[Line, ...]
    warnings: tuple[str, ...]


def referral_fee(price: Decimal, amazon: Amazon) -> Decimal:
    """Referral fee before the per-item minimum."""
    if not amazon.referral_tiers:
        return price * (amazon.referral_rate or ZERO)
    if amazon.referral_tier_basis == "whole":
        for tier in amazon.referral_tiers:
            if tier.up_to is None or price <= tier.up_to:
                return price * tier.rate
    fee, lower = ZERO, ZERO
    for tier in amazon.referral_tiers:
        upper = price if tier.up_to is None else min(price, tier.up_to)
        if upper > lower:
            fee += (upper - lower) * tier.rate
            lower = upper
    return fee


@exact
def calculate(inp: CalcInput) -> UnitResult:
    warnings: list[str] = []
    unit, ship, amazon, returns = inp.unit, inp.shipment, inp.amazon, inp.returns
    price, qty = inp.price, Decimal(inp.order_qty)

    dutiable_packaging = (
        unit.packaging if unit.packaging_dutiable is None else (unit.packaging_dutiable)
    )
    dutiable_value = unit.manufacturing + dutiable_packaging + unit.assists
    duty_lines = [
        Line(f"duty_{i}_{c.kind}", c.label, "import", -(dutiable_value * c.rate))
        for i, c in enumerate(inp.duty.stack())
    ]
    if inp.duty.specific_per_unit:
        duty_lines.append(
            Line("duty_specific", "Specific duty", "import", -inp.duty.specific_per_unit)
        )
    duty = -sum((line.amount for line in duty_lines), ZERO)
    if not duty_lines:
        warnings.append("no_duty")

    entry_value = dutiable_value * qty
    if ship.mpf is not None:
        mpf = ship.mpf
    elif inp.customs is not None:
        mpf = clamp(entry_value * inp.customs.mpf_rate, inp.customs.mpf_min, inp.customs.mpf_max)
    else:
        mpf = ZERO
        warnings.append("no_mpf")
    if ship.hmf is not None:
        hmf = ship.hmf
    elif inp.customs is not None and inp.customs.transport == "ocean":
        hmf = entry_value * inp.customs.hmf_rate
    else:
        hmf = ZERO

    shipment_total = (
        ship.freight_insurance
        + ship.freight
        + ship.insurance
        + ship.brokerage
        + ship.inspection
        + ship.drayage
        + ship.other
        + mpf
        + hmf
    )
    shipment_per_unit = shipment_total / qty
    landed = unit.manufacturing + unit.packaging + unit.prep + duty + shipment_per_unit

    raw_referral = referral_fee(price, amazon)
    referral = max(raw_referral, amazon.referral_min)
    if raw_referral < amazon.referral_min:
        warnings.append("referral_minimum_applied")
    if inp.fulfilment == "FBA":
        fulfilment, storage, inbound = (
            amazon.fulfilment_fee,
            amazon.storage_per_unit,
            amazon.inbound_per_unit,
        )
    else:
        fulfilment = inp.fbm.pick_pack + inp.fbm.shipping
        storage, inbound = inp.fbm.storage_per_unit, ZERO
    other_fees = amazon.other_per_unit

    # A refund reverses the sale: the price goes back, part of the referral fee comes back,
    # and a resellable unit returns to stock at its landed cost.
    referral_refund = referral - min(returns.admin_cap, returns.admin_share * referral)
    return_loss = returns.rate * (
        price - referral_refund + returns.processing_fee - returns.resellable_share * landed
    )

    cm1 = (
        price
        - referral
        - fulfilment
        - storage
        - inbound
        - other_fees
        - return_loss
        - landed
        - unit.other_variable
    )
    tacos = inp.ads.effective_tacos()
    ad = price * tacos
    cm2 = cm1 - ad
    if cm2 <= 0:
        warnings.append("price_below_variable_cost")

    fixed = inp.launch_fixed + (inp.period.fixed_operating if inp.period else ZERO)
    breakeven_units = ceil_units(fixed / cm2) if cm2 > 0 else None

    period: PeriodResult | None = None
    if inp.period is not None:
        p = inp.period
        operating = cm2 * p.units - p.fixed_operating - p.launch_amortisation
        tax = max(ZERO, operating - p.interest) * p.income_tax_rate
        period = PeriodResult(
            units=p.units,
            revenue=price * p.units,
            contribution=cm2 * p.units,
            operating_profit=operating,
            income_tax=tax,
            net_profit=operating - p.interest - tax,
        )

    lines = (
        Line("price", "Selling price", "revenue", price),
        Line("manufacturing", "Manufacturing", "product", -unit.manufacturing),
        Line("packaging", "Packaging", "product", -unit.packaging),
        Line("prep", "Prep", "product", -unit.prep),
        *duty_lines,
        Line("shipment", "Freight and customs fees", "import", -shipment_per_unit),
        Line("referral", "Referral fee", "amazon", -referral),
        Line(
            "fulfilment",
            "FBA fulfilment" if inp.fulfilment == "FBA" else "Pick, pack and shipping",
            "amazon",
            -fulfilment,
        ),
        Line("storage", "Storage", "amazon", -storage),
        Line("inbound", "Inbound", "amazon", -inbound),
        Line("other_fees", "Other Amazon fees", "amazon", -other_fees),
        Line("returns", "Returns", "returns", -return_loss),
        Line("other_variable", "Other variable costs", "product", -unit.other_variable),
        Line("ads", "Advertising", "ads", -ad),
    )

    return UnitResult(
        price=price,
        dutiable_value=dutiable_value,
        duty=duty,
        mpf=mpf,
        hmf=hmf,
        shipment_per_unit=shipment_per_unit,
        landed=landed,
        referral=referral,
        fulfilment=fulfilment,
        storage=storage,
        inbound=inbound,
        other_fees=other_fees,
        referral_refund=referral_refund,
        return_loss=return_loss,
        other_variable=unit.other_variable,
        cm1=cm1,
        tacos=tacos,
        ad=ad,
        cm2=cm2,
        margin_after_ad=cm2 / price,
        breakeven_tacos=cm1 / price,
        unit_roi=cm2 / landed if landed > 0 else None,
        breakeven_units=breakeven_units,
        order_cost=landed * qty,
        period=period,
        lines=tuple(line for line in lines if line.amount != 0 or line.key == "price"),
        warnings=tuple(warnings),
    )
