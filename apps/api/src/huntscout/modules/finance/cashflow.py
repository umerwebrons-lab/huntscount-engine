"""Cash timeline: supplier payments, freight, duty, sales ramp, Amazon payouts and reorders.

Sales are gross units shipped to customers. A resellable return goes back into stock in the
next period, so cash and unit contribution reconcile over a full sell-through.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field

from huntscout.modules.finance.engine import UnitResult, calculate
from huntscout.modules.finance.money import ONE, ZERO, Money, Number, Rate, exact
from huntscout.modules.finance.scenarios import apply
from huntscout.modules.finance.schema import CalcInput, Drivers, Model

Periods = Annotated[int, Field(ge=0, le=24)]


class Reorder(Model):
    enabled: bool = False
    # Units per reorder. None repeats the first order's quantity.
    qty: Annotated[int, Field(ge=1, le=10_000_000)] | None = None
    safety_stock: Annotated[Number, Field(ge=0)] = ZERO


class CashflowParams(Model):
    period: Literal["month", "week"] = "month"
    horizon: Annotated[int, Field(ge=1, le=104)] = 12
    # Steady-state demand per period, in gross units.
    units_per_period: Annotated[Number, Field(ge=0)]
    # Share of steady demand in the first selling periods; full demand afterwards.
    ramp: tuple[Rate, ...] = Field(
        default=(Decimal("0.25"), Decimal("0.5"), Decimal("0.75")), max_length=24
    )
    production_periods: Periods = 1
    transit_periods: Periods = 1
    checkin_periods: Periods = 0
    deposit_share: Rate = Decimal("0.30")
    payout_delay_periods: Annotated[int, Field(ge=0, le=6)] = 1
    reserve_share: Rate = ZERO
    reserve_periods: Annotated[int, Field(ge=0, le=6)] = 1
    fixed_per_period: Money = ZERO
    reorder: Reorder = Reorder()
    available_capital: Money | None = None
    contingency_share: Rate = Decimal("0.15")


class CashflowInput(CashflowParams):
    calc: CalcInput


@dataclass(frozen=True)
class Row:
    index: int
    units_sold: Decimal
    lost_sales: Decimal
    units_on_hand: Decimal
    units_on_order: Decimal
    cash_in: Decimal
    supplier: Decimal
    freight: Decimal
    duty_and_fees: Decimal
    advertising: Decimal
    fixed: Decimal
    other: Decimal
    net: Decimal
    cumulative: Decimal
    # Cash position if the period's payments all leave before its payouts arrive.
    low_point: Decimal
    inventory_at_cost: Decimal
    receivables: Decimal
    payables: Decimal

    @property
    def cash_out(self) -> Decimal:
        return (
            self.supplier
            + self.freight
            + self.duty_and_fees
            + self.advertising
            + self.fixed
            + self.other
        )

    @property
    def working_capital(self) -> Decimal:
        return self.inventory_at_cost + self.receivables - self.payables


@dataclass(frozen=True)
class CashflowResult:
    unit: UnitResult
    rows: tuple[Row, ...]
    initial_capital: Decimal
    peak_capital: Decimal
    trough_period: int | None
    # Period in which cumulative cash is back at zero or above. None: not within the horizon.
    recovery_period: int | None
    ending_cash: Decimal
    cash_roi: Decimal | None
    units_sold: Decimal
    lost_sales: Decimal
    orders_placed: int


@dataclass
class _Order:
    qty: Decimal
    placed: int
    ship_at: int
    entry_at: int
    available_at: int
    due: dict[int, dict[str, Decimal]] = field(default_factory=dict)


def _add(book: dict[int, Decimal], period: int, amount: Decimal) -> None:
    book[period] = book.get(period, ZERO) + amount


@exact
def simulate(inp: CashflowInput, drivers: Drivers | None = None) -> CashflowResult:
    calc = apply(inp.calc, drivers) if drivers else inp.calc
    unit = calculate(calc)
    steady = inp.units_per_period * (ONE + (drivers.volume_pct if drivers else ZERO))
    returns, ship = calc.returns, calc.shipment
    base_qty = Decimal(calc.order_qty)

    supplier_unit = calc.unit.manufacturing + calc.unit.packaging
    at_shipment = ship.freight_insurance + ship.freight + ship.insurance + ship.inspection
    at_entry = ship.brokerage + ship.drayage + ship.other + unit.mpf + unit.hmf
    proceeds_unit = (
        unit.price
        - unit.referral
        - unit.fulfilment
        - unit.storage
        - unit.inbound
        - unit.other_fees
        - returns.rate * (unit.price - unit.referral_refund + returns.processing_fee)
    )
    restock_share = returns.rate * returns.resellable_share
    lead = inp.production_periods + inp.transit_periods + inp.checkin_periods
    reorder_point = steady * lead + inp.reorder.safety_stock
    reorder_qty = Decimal(inp.reorder.qty) if inp.reorder.qty else base_qty

    orders: list[_Order] = []

    def place(qty: Decimal, period: int) -> None:
        ship_at = period + inp.production_periods
        entry_at = ship_at + inp.transit_periods
        order = _Order(qty, period, ship_at, entry_at, entry_at + inp.checkin_periods)
        scale = qty / base_qty
        goods = supplier_unit * qty
        for when, kind, amount in (
            (period, "supplier", goods * inp.deposit_share),
            (ship_at, "supplier", goods * (ONE - inp.deposit_share)),
            (ship_at, "freight", at_shipment * scale),
            (entry_at, "duty_and_fees", unit.duty * qty + at_entry * scale),
            (entry_at, "other", calc.unit.prep * qty),
        ):
            bucket = order.due.setdefault(when, {})
            bucket[kind] = bucket.get(kind, ZERO) + amount
        orders.append(order)

    payouts: dict[int, Decimal] = {}
    on_hand, restock, cumulative = ZERO, ZERO, ZERO
    selling_periods = 0
    rows: list[Row] = []

    for t in range(inp.horizon):
        on_hand += restock + sum((o.qty for o in orders if o.available_at == t), ZERO)
        on_order = sum((o.qty for o in orders if o.available_at > t), ZERO)
        if t == 0:
            place(base_qty, 0)
            on_order = base_qty if lead > 0 else ZERO
            on_hand += base_qty if lead == 0 else ZERO
        elif inp.reorder.enabled and steady > 0 and on_hand + on_order <= reorder_point:
            place(reorder_qty, t)
            if lead == 0:
                on_hand += reorder_qty
            else:
                on_order += reorder_qty

        out = {"supplier": ZERO, "freight": ZERO, "duty_and_fees": ZERO, "other": ZERO}
        for order in orders:
            for kind, amount in order.due.get(t, {}).items():
                out[kind] += amount

        started = selling_periods > 0 or on_hand > 0
        share = inp.ramp[selling_periods] if selling_periods < len(inp.ramp) else ONE
        demand = steady * share if started else ZERO
        sold = min(demand, on_hand)
        if started:
            selling_periods += 1
        on_hand -= sold
        restock = sold * restock_share

        proceeds = sold * proceeds_unit
        release = t + inp.payout_delay_periods
        _add(payouts, release, proceeds * (ONE - inp.reserve_share))
        _add(payouts, release + inp.reserve_periods, proceeds * inp.reserve_share)
        cash_in = payouts.pop(t, ZERO)

        advertising = sold * unit.ad
        fixed = inp.fixed_per_period + (calc.launch_fixed if t == 0 else ZERO)
        out["other"] += sold * unit.other_variable
        spent = sum(out.values(), ZERO) + advertising + fixed
        net = cash_in - spent
        low_point = cumulative - spent
        cumulative += net

        payables = sum(
            (
                amount
                for order in orders
                for when, bucket in order.due.items()
                if when > t
                for amount in bucket.values()
            ),
            ZERO,
        )
        rows.append(
            Row(
                index=t,
                units_sold=sold,
                lost_sales=demand - sold,
                units_on_hand=on_hand,
                units_on_order=on_order,
                cash_in=cash_in,
                supplier=out["supplier"],
                freight=out["freight"],
                duty_and_fees=out["duty_and_fees"],
                advertising=advertising,
                fixed=fixed,
                other=out["other"],
                net=net,
                cumulative=cumulative,
                low_point=low_point,
                inventory_at_cost=(on_hand + on_order + restock) * unit.landed,
                receivables=sum(payouts.values(), ZERO),
                payables=payables,
            )
        )

    first_payout = next((r.index for r in rows if r.cash_in > 0), inp.horizon)
    initial = sum((r.cash_out for r in rows[: max(first_payout, 1)]), ZERO)
    lowest = min(rows, key=lambda r: r.low_point)
    peak = max(ZERO, -lowest.low_point)
    trough = lowest.index if peak > 0 else None
    recovery: int | None = 0
    if trough is not None:
        recovery = next((r.index for r in rows[trough:] if r.cumulative >= 0), None)
    return CashflowResult(
        unit=unit,
        rows=tuple(rows),
        initial_capital=initial,
        peak_capital=peak,
        trough_period=trough,
        recovery_period=recovery,
        ending_cash=cumulative,
        cash_roi=cumulative / peak if peak > 0 else None,
        units_sold=sum((r.units_sold for r in rows), ZERO),
        lost_sales=sum((r.lost_sales for r in rows), ZERO),
        orders_placed=len(orders),
    )


@dataclass(frozen=True)
class BudgetGate:
    available: Decimal
    limit: Decimal
    peak_conservative: Decimal
    passes: bool


@exact
def budget_gate(inp: CashflowInput, conservative: CashflowResult) -> BudgetGate | None:
    """Peak capital in the conservative case must fit the capital left after a contingency."""
    if inp.available_capital is None:
        return None
    limit = inp.available_capital * (ONE - inp.contingency_share)
    peak = conservative.peak_capital
    return BudgetGate(inp.available_capital, limit, peak, peak <= limit)
