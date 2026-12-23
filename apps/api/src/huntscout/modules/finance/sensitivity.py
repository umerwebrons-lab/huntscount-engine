"""One-driver (tornado), two-driver (grid) and break-even sensitivity."""

from dataclasses import dataclass
from decimal import Decimal
from typing import get_args

from huntscout.modules.finance.engine import UnitResult, calculate
from huntscout.modules.finance.money import ONE, ZERO, exact
from huntscout.modules.finance.scenarios import apply, total_duty_rate
from huntscout.modules.finance.schema import CalcInput, DriverName, Drivers

DRIVERS: tuple[DriverName, ...] = get_args(DriverName)
_STEPS = 70
_TOLERANCE = Decimal("1e-9")


def drivers(**deltas: Decimal) -> Drivers:
    """Drivers from computed values, without re-validating their bounds."""
    return Drivers.model_construct(None, **deltas)


def _run(inp: CalcInput, driver: DriverName, delta: Decimal) -> UnitResult:
    return calculate(apply(inp, drivers(**{str(driver): delta})))


def _profit(result: UnitResult) -> Decimal | None:
    return result.period.operating_profit if result.period else None


@dataclass(frozen=True)
class Bar:
    driver: DriverName
    low_delta: Decimal
    high_delta: Decimal
    cm2_low: Decimal
    cm2_high: Decimal
    profit_low: Decimal | None
    profit_high: Decimal | None

    @property
    def swing(self) -> Decimal:
        if self.profit_low is not None and self.profit_high is not None:
            return abs(self.profit_high - self.profit_low)
        return abs(self.cm2_high - self.cm2_low)


@exact
def tornado(inp: CalcInput, low: Drivers, high: Drivers) -> list[Bar]:
    """Moves one driver at a time between its low and high value. Largest effect first."""
    bars = []
    for driver in DRIVERS:
        low_delta, high_delta = getattr(low, driver), getattr(high, driver)
        a, b = _run(inp, driver, low_delta), _run(inp, driver, high_delta)
        bars.append(Bar(driver, low_delta, high_delta, a.cm2, b.cm2, _profit(a), _profit(b)))
    return sorted(bars, key=lambda bar: bar.swing, reverse=True)


@dataclass(frozen=True)
class Crossing:
    """Where contribution after ads (or period profit, for volume) reaches zero."""

    driver: DriverName
    delta: Decimal
    # The driver's absolute level at that point: a price, a cost, a rate or units.
    level: Decimal


def _bounds(inp: CalcInput, driver: DriverName) -> tuple[Decimal, Decimal]:
    ten = Decimal(10)
    if driver == "tacos_points":
        tacos = inp.ads.effective_tacos()
        return -tacos, ONE - tacos
    if driver == "return_points":
        return -inp.returns.rate, ONE - inp.returns.rate
    if driver == "duty_points":
        return -total_duty_rate(inp), ten
    if driver == "price_pct":
        return Decimal("-0.99"), ten
    return -ONE, ten


def _level(inp: CalcInput, driver: DriverName, delta: Decimal) -> Decimal:
    ship = inp.shipment
    if driver == "price_pct":
        return inp.price * (ONE + delta)
    if driver == "manufacturing_pct":
        return inp.unit.manufacturing * (ONE + delta)
    if driver == "freight_pct":
        return (ship.freight_insurance + ship.freight + ship.insurance) * (ONE + delta)
    if driver == "tacos_points":
        return inp.ads.effective_tacos() + delta
    if driver == "duty_points":
        return total_duty_rate(inp) + delta
    if driver == "return_points":
        return inp.returns.rate + delta
    return (inp.period.units if inp.period else ZERO) * (ONE + delta)


@exact
def crossings(inp: CalcInput) -> list[Crossing]:
    """Break-even level of each driver, by bisection. Drivers with no crossing are left out."""
    found = []
    for driver in DRIVERS:
        by_profit = driver == "volume_pct"
        if by_profit and inp.period is None:
            continue

        def value(
            delta: Decimal, driver: DriverName = driver, by_profit: bool = by_profit
        ) -> Decimal:
            result = _run(inp, driver, delta)
            return (_profit(result) or ZERO) if by_profit else result.cm2

        low, high = _bounds(inp, driver)
        at_low, at_high = value(low), value(high)
        if at_low == 0:
            # Selling nothing and earning nothing is not a break-even point.
            if not by_profit:
                found.append(Crossing(driver, low, _level(inp, driver, low)))
            continue
        if at_high == 0 or (at_low > 0) == (at_high > 0):
            if at_high == 0:
                found.append(Crossing(driver, high, _level(inp, driver, high)))
            continue
        for _ in range(_STEPS):
            middle = (low + high) / 2
            at_middle = value(middle)
            if (at_middle > 0) == (at_low > 0):
                low = middle
            else:
                high = middle
            if high - low < _TOLERANCE:
                break
        delta = (low + high) / 2
        found.append(Crossing(driver, delta, _level(inp, driver, delta)))
    return found


@dataclass(frozen=True)
class Cell:
    cm2: Decimal
    margin: Decimal
    profit: Decimal | None


@exact
def grid(
    inp: CalcInput,
    x: DriverName,
    x_values: tuple[Decimal, ...],
    y: DriverName,
    y_values: tuple[Decimal, ...],
) -> list[list[Cell]]:
    """Rows follow y_values, columns follow x_values."""
    rows = []
    for y_delta in y_values:
        row = []
        for x_delta in x_values:
            result = calculate(apply(inp, drivers(**{str(x): x_delta, str(y): y_delta})))
            row.append(Cell(result.cm2, result.margin_after_ad, _profit(result)))
        rows.append(row)
    return rows
