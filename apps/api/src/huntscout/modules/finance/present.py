"""Rounding for output: money to 2 places (unit detail to 4), rates to 4, half-up."""

from decimal import Decimal

from pydantic import BaseModel

from huntscout.modules.finance import ENGINE_VERSION
from huntscout.modules.finance.cashflow import BudgetGate, CashflowResult
from huntscout.modules.finance.engine import PeriodResult, UnitResult
from huntscout.modules.finance.inventory import InventoryResult
from huntscout.modules.finance.money import money2, money4, rate4
from huntscout.modules.finance.risk import CapitalRisk, Histogram, RiskResult, Spread
from huntscout.modules.finance.schema import CalcInput
from huntscout.modules.finance.sensitivity import Bar, Cell, Crossing

WARNINGS = {
    "no_duty": "No duty is included. Confirm the duty rate for this product and origin.",
    "no_mpf": "No customs processing fee is included.",
    "referral_minimum_applied": "The per-item minimum referral fee applies at this price.",
    "price_below_variable_cost": (
        "The price does not cover variable costs: contribution after ads is zero or negative."
    ),
}


def _opt2(value: Decimal | None) -> str | None:
    return None if value is None else money2(value)


def _opt4(value: Decimal | None) -> str | None:
    return None if value is None else rate4(value)


class WarningOut(BaseModel):
    code: str
    message: str


class LineOut(BaseModel):
    key: str
    label: str
    group: str
    amount: str
    share_of_price: str


class PeriodOut(BaseModel):
    units: str
    revenue: str
    contribution: str
    operating_profit: str
    income_tax: str
    net_profit: str


class UnitOut(BaseModel):
    engine_version: str
    fee_table_version: str | None
    tariff_set_version: str | None
    price: str
    landed_unit_cost: str
    contribution_pre_ad: str
    contribution_after_ad: str
    ad_per_unit: str
    tacos: str
    margin_after_ad: str
    breakeven_tacos: str
    unit_roi: str | None
    breakeven_units: int | None
    order_cost: str
    # The same per-unit values at four places.
    precise: dict[str, str]
    period: PeriodOut | None
    breakdown: list[LineOut]
    warnings: list[WarningOut]


def warning(code: str, message: str | None = None) -> WarningOut:
    return WarningOut(code=code, message=message or WARNINGS[code])


def period_out(p: PeriodResult) -> PeriodOut:
    return PeriodOut(
        units=money2(p.units),
        revenue=money2(p.revenue),
        contribution=money2(p.contribution),
        operating_profit=money2(p.operating_profit),
        income_tax=money2(p.income_tax),
        net_profit=money2(p.net_profit),
    )


def unit_out(inp: CalcInput, r: UnitResult, extra: list[WarningOut] | None = None) -> UnitOut:
    precise = {
        "dutiable_value": r.dutiable_value,
        "duty": r.duty,
        "shipment": r.shipment_per_unit,
        "landed": r.landed,
        "referral": r.referral,
        "fulfilment": r.fulfilment,
        "storage": r.storage,
        "inbound": r.inbound,
        "other_fees": r.other_fees,
        "return_loss": r.return_loss,
        "contribution_pre_ad": r.cm1,
        "ad": r.ad,
        "contribution_after_ad": r.cm2,
    }
    return UnitOut(
        engine_version=ENGINE_VERSION,
        fee_table_version=inp.fee_table_version,
        tariff_set_version=inp.tariff_set_version,
        price=money2(r.price),
        landed_unit_cost=money2(r.landed),
        contribution_pre_ad=money2(r.cm1),
        contribution_after_ad=money2(r.cm2),
        ad_per_unit=money2(r.ad),
        tacos=rate4(r.tacos),
        margin_after_ad=rate4(r.margin_after_ad),
        breakeven_tacos=rate4(r.breakeven_tacos),
        unit_roi=_opt4(r.unit_roi),
        breakeven_units=r.breakeven_units,
        order_cost=money2(r.order_cost),
        precise={key: money4(value) for key, value in precise.items()},
        period=period_out(r.period) if r.period else None,
        breakdown=[
            LineOut(
                key=line.key,
                label=line.label,
                group=line.group,
                amount=money4(line.amount),
                share_of_price=rate4(line.amount / r.price),
            )
            for line in r.lines
        ],
        warnings=[warning(code) for code in r.warnings] + (extra or []),
    )


class BarOut(BaseModel):
    driver: str
    low_delta: str
    high_delta: str
    cm2_low: str
    cm2_high: str
    profit_low: str | None
    profit_high: str | None


def bar_out(bar: Bar) -> BarOut:
    return BarOut(
        driver=bar.driver,
        low_delta=rate4(bar.low_delta),
        high_delta=rate4(bar.high_delta),
        cm2_low=money4(bar.cm2_low),
        cm2_high=money4(bar.cm2_high),
        profit_low=_opt2(bar.profit_low),
        profit_high=_opt2(bar.profit_high),
    )


class CrossingOut(BaseModel):
    driver: str
    delta: str
    level: str


# A price, an order's freight and a unit count are whole-cent figures; the rest is unit detail.
_LEVEL_IN_CENTS = frozenset({"price_pct", "freight_pct", "volume_pct"})


def crossing_out(crossing: Crossing) -> CrossingOut:
    fmt = money2 if crossing.driver in _LEVEL_IN_CENTS else money4
    return CrossingOut(
        driver=crossing.driver, delta=rate4(crossing.delta), level=fmt(crossing.level)
    )


class CellOut(BaseModel):
    cm2: str
    margin: str
    profit: str | None


def cell_out(cell: Cell) -> CellOut:
    return CellOut(cm2=money2(cell.cm2), margin=rate4(cell.margin), profit=_opt2(cell.profit))


class RowOut(BaseModel):
    index: int
    units_sold: str
    lost_sales: str
    units_on_hand: str
    units_on_order: str
    cash_in: str
    cash_out: str
    supplier: str
    freight: str
    duty_and_fees: str
    advertising: str
    fixed: str
    other: str
    net: str
    cumulative: str
    low_point: str
    inventory_at_cost: str
    receivables: str
    payables: str
    working_capital: str


class CashflowOut(BaseModel):
    rows: list[RowOut]
    initial_capital: str
    peak_capital: str
    trough_period: int | None
    recovery_period: int | None
    ending_cash: str
    cash_roi: str | None
    units_sold: str
    lost_sales: str
    orders_placed: int


def cashflow_out(result: CashflowResult) -> CashflowOut:
    money_fields = (
        "units_sold",
        "lost_sales",
        "units_on_hand",
        "units_on_order",
        "cash_in",
        "cash_out",
        "supplier",
        "freight",
        "duty_and_fees",
        "advertising",
        "fixed",
        "other",
        "net",
        "cumulative",
        "low_point",
        "inventory_at_cost",
        "receivables",
        "payables",
        "working_capital",
    )
    return CashflowOut(
        rows=[
            RowOut(index=row.index, **{name: money2(getattr(row, name)) for name in money_fields})
            for row in result.rows
        ],
        initial_capital=money2(result.initial_capital),
        peak_capital=money2(result.peak_capital),
        trough_period=result.trough_period,
        recovery_period=result.recovery_period,
        ending_cash=money2(result.ending_cash),
        cash_roi=_opt4(result.cash_roi),
        units_sold=money2(result.units_sold),
        lost_sales=money2(result.lost_sales),
        orders_placed=result.orders_placed,
    )


class BudgetGateOut(BaseModel):
    available: str
    limit: str
    peak_conservative: str
    passes: bool


def budget_gate_out(gate: BudgetGate) -> BudgetGateOut:
    return BudgetGateOut(
        available=money2(gate.available),
        limit=money2(gate.limit),
        peak_conservative=money2(gate.peak_conservative),
        passes=gate.passes,
    )


class SpreadOut(BaseModel):
    mean: str
    p5: str
    p25: str
    p50: str
    p75: str
    p95: str


def _spread_out(spread: Spread, places: int) -> SpreadOut:
    fmt = money2 if places == 2 else money4
    return SpreadOut(
        mean=fmt(spread.mean),
        p5=fmt(spread.p5),
        p25=fmt(spread.p25),
        p50=fmt(spread.p50),
        p75=fmt(spread.p75),
        p95=fmt(spread.p95),
    )


class HistogramOut(BaseModel):
    start: str
    width: str
    counts: list[int]


class CapitalRiskOut(BaseModel):
    iterations: int
    peak_capital: SpreadOut
    probability_over_budget: str | None
    probability_not_recovered: str


class RiskOut(BaseModel):
    engine_version: str
    iterations: int
    seed: int
    cm2: SpreadOut
    margin: SpreadOut
    profit: SpreadOut | None
    probability_of_loss: str
    probability_below_target: str | None
    histogram: HistogramOut
    capital: CapitalRiskOut | None


def _capital_out(capital: CapitalRisk) -> CapitalRiskOut:
    return CapitalRiskOut(
        iterations=capital.iterations,
        peak_capital=_spread_out(capital.peak_capital, 2),
        probability_over_budget=_opt4(capital.probability_over_budget),
        probability_not_recovered=rate4(capital.probability_not_recovered),
    )


def _histogram_out(histogram: Histogram) -> HistogramOut:
    return HistogramOut(
        start=money4(histogram.start), width=money4(histogram.width), counts=list(histogram.counts)
    )


def risk_out(result: RiskResult) -> RiskOut:
    return RiskOut(
        engine_version=ENGINE_VERSION,
        iterations=result.iterations,
        seed=result.seed,
        cm2=_spread_out(result.cm2, 4),
        margin=_spread_out(result.margin, 4),
        profit=_spread_out(result.profit, 2) if result.profit else None,
        probability_of_loss=rate4(result.probability_of_loss),
        probability_below_target=_opt4(result.probability_below_target),
        histogram=_histogram_out(result.histogram),
        capital=_capital_out(result.capital) if result.capital else None,
    )


class InventoryOut(BaseModel):
    z: str
    safety_stock: str
    reorder_point: str
    days_of_cover: str | None
    turnover: str | None


def inventory_out(result: InventoryResult) -> InventoryOut:
    return InventoryOut(
        z=rate4(result.z),
        safety_stock=money2(result.safety_stock),
        reorder_point=money2(result.reorder_point),
        days_of_cover=_opt2(result.days_of_cover),
        turnover=_opt2(result.turnover),
    )
