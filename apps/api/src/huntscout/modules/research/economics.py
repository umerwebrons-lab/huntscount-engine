"""What a product may cost: the highest landed cost that still leaves the margin asked for.

Nobody knows what a product costs before a supplier has quoted it, and this code never makes
a cost up. It turns the question round. The price is known. Amazon's fees follow from the
price, the package and the workspace's fee tables. Advertising and returns are the user's
planning figures. What is left, after the margin the user wants, is the most one unit may
cost to land in Amazon's warehouse: product, packaging, freight and duty together. The
user's capital sets a second limit: a first order has to be paid for.

Every figure comes from the financial engine (docs/09-financial-spec.md); nothing is worked
out twice. Profit after ads is a straight line in the landed cost, so two runs of the engine
give the line and the ceiling is where it meets the margin target.
"""

from dataclasses import dataclass
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal
from typing import Literal

from huntscout.modules.finance import fees
from huntscout.modules.finance.engine import UnitResult, calculate
from huntscout.modules.finance.money import ZERO, exact
from huntscout.modules.finance.schema import Ads, Amazon, CalcInput, Returns, UnitCosts

_CENT = Decimal("0.01")
_FOUR = Decimal("0.0001")

# Used when a mission does not say otherwise. They are planning figures, not findings, and
# every result that uses them lists them.
DEFAULT_ADS_SHARE = Decimal("0.12")
DEFAULT_RETURN_RATE = Decimal("0.05")
DEFAULT_FIRST_ORDER_UNITS = 500


@dataclass(frozen=True)
class Plan:
    """The user's planning figures. They are choices, not evidence."""

    capital: Decimal
    target_margin: Decimal
    ads_share: Decimal
    return_rate: Decimal
    first_order_units: int
    # The user's own guess at the landed cost, as a share of the price. Optional.
    landed_cost_share: Decimal | None = None


@dataclass(frozen=True)
class AmazonFees:
    referral: fees.ReferralCategory
    fulfilment_fee: Decimal
    # None when no storage table covers the date; the result then leaves storage out.
    storage_per_unit: Decimal | None


@dataclass(frozen=True)
class Line:
    """One step from the price down to the profit, for one unit. Costs are negative."""

    key: str
    label: str
    amount: Decimal


@dataclass(frozen=True)
class AssumedCost:
    """The same sums at the landed cost the user guessed."""

    landed: Decimal
    unit_profit: Decimal
    margin_after_ads: Decimal
    unit_roi: Decimal | None
    meets_target: bool
    first_order_cost: Decimal
    within_capital: bool


@dataclass(frozen=True)
class Economics:
    price: Decimal
    # False when even a product that cost nothing would miss the margin target.
    feasible: bool
    # The most one unit may cost to land and still meet the margin target.
    margin_ceiling: Decimal
    # The most one unit may cost for the first order to fit the capital.
    capital_ceiling: Decimal
    # The lower of the two, never below zero.
    ceiling: Decimal
    binding: Literal["margin", "capital"]
    # The ceiling as a share of the price.
    headroom: Decimal
    # Profit a unit after ads when the product costs exactly the ceiling.
    unit_profit: Decimal
    margin_at_ceiling: Decimal
    first_order_units: int
    first_order_cost: Decimal
    first_order_share: Decimal
    lines: tuple[Line, ...]
    assumed: AssumedCost | None


def _run(price: Decimal, landed: Decimal, amazon: AmazonFees, plan: Plan) -> UnitResult:
    return calculate(
        CalcInput(
            fulfilment="FBA",
            price=price,
            order_qty=plan.first_order_units,
            # The whole landed cost in one figure: the engine adds nothing to it.
            unit=UnitCosts(manufacturing=landed),
            amazon=Amazon(
                referral_tiers=amazon.referral.tiers,
                referral_tier_basis=amazon.referral.tier_basis,
                referral_min=amazon.referral.minimum,
                fulfilment_fee=amazon.fulfilment_fee.quantize(_FOUR, ROUND_HALF_UP),
                storage_per_unit=(amazon.storage_per_unit or ZERO).quantize(_FOUR, ROUND_HALF_UP),
            ),
            returns=Returns(rate=plan.return_rate),
            ads=Ads(tacos=plan.ads_share),
        )
    )


def _floor_cents(value: Decimal) -> Decimal:
    return value.quantize(_CENT, ROUND_FLOOR)


@exact
def cost_ceiling(price: Decimal, amazon: AmazonFees, plan: Plan) -> Economics:
    """The highest landed cost that meets the margin target and fits the capital."""
    at_zero = _run(price, ZERO, amazon, plan)
    at_one = _run(price, Decimal(1), amazon, plan)
    # Each dollar of landed cost takes this much profit: a dollar, less what a resellable
    # return gives back.
    slope = at_zero.cm2 - at_one.cm2
    wanted = plan.target_margin * price
    # Rounded down to the cent, so that the cost shown always meets the target.
    margin_ceiling = _floor_cents((at_zero.cm2 - wanted) / slope)
    capital_ceiling = _floor_cents(plan.capital / plan.first_order_units)
    feasible = margin_ceiling > 0
    ceiling = max(ZERO, min(margin_ceiling, capital_ceiling))
    binding: Literal["margin", "capital"] = (
        "capital" if capital_ceiling < margin_ceiling else "margin"
    )

    at = _run(price, ceiling, amazon, plan)
    first_order_cost = ceiling * plan.first_order_units
    lines = (
        Line("price", "Selling price", price),
        Line("referral", "Amazon referral fee", -at.referral),
        Line("fulfilment", "FBA fulfilment fee", -at.fulfilment),
        Line("storage", "Storage", -at.storage),
        Line("returns", "Returns", -at.return_loss),
        Line("ads", "Advertising", -at.ad),
        Line("landed", "Product, landed", -ceiling),
        Line("profit", "Profit after ads", at.cm2),
    )

    assumed: AssumedCost | None = None
    if plan.landed_cost_share is not None:
        landed = (plan.landed_cost_share * price).quantize(_CENT, ROUND_HALF_UP)
        guess = _run(price, landed, amazon, plan)
        assumed = AssumedCost(
            landed=landed,
            unit_profit=guess.cm2,
            margin_after_ads=guess.margin_after_ad,
            unit_roi=guess.unit_roi,
            meets_target=guess.margin_after_ad >= plan.target_margin,
            first_order_cost=landed * plan.first_order_units,
            within_capital=landed * plan.first_order_units <= plan.capital,
        )

    return Economics(
        price=price,
        feasible=feasible,
        margin_ceiling=margin_ceiling,
        capital_ceiling=capital_ceiling,
        ceiling=ceiling,
        binding=binding,
        headroom=ceiling / price,
        unit_profit=at.cm2,
        margin_at_ceiling=at.margin_after_ad,
        first_order_units=plan.first_order_units,
        first_order_cost=first_order_cost,
        first_order_share=first_order_cost / plan.capital,
        lines=tuple(
            line for line in lines if line.amount != 0 or line.key in ("price", "landed", "profit")
        ),
        assumed=assumed,
    )
