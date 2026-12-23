"""Seeded simulation of profit and capital across the range of every driver at once.

Each driver is drawn from a triangular distribution between its low and high value with the
base case as the most likely point. The same seed always gives the same result.
"""

import random
from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated

from pydantic import Field

from huntscout.modules.finance.cashflow import CashflowInput, simulate
from huntscout.modules.finance.engine import calculate
from huntscout.modules.finance.money import ONE, ZERO, Rate, exact
from huntscout.modules.finance.scenarios import apply
from huntscout.modules.finance.schema import CalcInput, Drivers, Model, ScenarioSet
from huntscout.modules.finance.sensitivity import DRIVERS, drivers

_DEFAULTS = ScenarioSet()
_BINS = 24
_CASHFLOW_CAP = 400


class RiskInput(Model):
    calc: CalcInput
    low: Drivers = _DEFAULTS.conservative
    high: Drivers = _DEFAULTS.optimistic
    iterations: Annotated[int, Field(ge=100, le=5000)] = 2000
    seed: Annotated[int, Field(ge=0, le=2**31 - 1)] = 1
    target_margin: Rate | None = None
    # When given, capital is simulated too (limited to fewer runs: it is much heavier).
    cashflow: CashflowInput | None = None


@dataclass(frozen=True)
class Spread:
    mean: Decimal
    p5: Decimal
    p25: Decimal
    p50: Decimal
    p75: Decimal
    p95: Decimal


@dataclass(frozen=True)
class Histogram:
    start: Decimal
    width: Decimal
    counts: tuple[int, ...]


@dataclass(frozen=True)
class CapitalRisk:
    iterations: int
    peak_capital: Spread
    # Share of runs whose peak capital is above the limit. None without available capital.
    probability_over_budget: Decimal | None
    probability_not_recovered: Decimal


@dataclass(frozen=True)
class RiskResult:
    iterations: int
    seed: int
    cm2: Spread
    margin: Spread
    profit: Spread | None
    probability_of_loss: Decimal
    probability_below_target: Decimal | None
    histogram: Histogram
    capital: CapitalRisk | None


def _quantile(ordered: list[Decimal], q: Decimal) -> Decimal:
    position = q * (len(ordered) - 1)
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def _spread(values: list[Decimal]) -> Spread:
    ordered = sorted(values)
    return Spread(
        mean=sum(ordered, ZERO) / len(ordered),
        **{
            f"p{name}": _quantile(ordered, Decimal(name) / 100)
            for name in ("5", "25", "50", "75", "95")
        },
    )


def _share(count: int, total: int) -> Decimal:
    return Decimal(count) / Decimal(total)


def _histogram(values: list[Decimal]) -> Histogram:
    low, high = min(values), max(values)
    if high == low:
        return Histogram(low, ZERO, (len(values),))
    width = (high - low) / _BINS
    counts = [0] * _BINS
    for value in values:
        counts[min(int((value - low) / width), _BINS - 1)] += 1
    return Histogram(low, width, tuple(counts))


def _draw(rng: random.Random, low: Drivers, high: Drivers) -> Drivers:
    values: dict[str, Decimal] = {}
    for driver in DRIVERS:
        a, b = sorted((getattr(low, driver), getattr(high, driver)))
        if a == b:
            values[driver] = a
            continue
        mode = min(max(ZERO, a), b)
        sample = rng.triangular(float(a), float(b), float(mode))
        values[driver] = Decimal(f"{sample:.6f}")
    return drivers(**values)


@exact
def run(inp: RiskInput) -> RiskResult:
    rng = random.Random(inp.seed)  # noqa: S311 - a reproducible simulation, not a secret
    cm2s, margins, profits, peaks = [], [], [], []
    not_recovered = 0
    capital_runs = min(inp.iterations, _CASHFLOW_CAP) if inp.cashflow else 0
    for i in range(inp.iterations):
        drivers = _draw(rng, inp.low, inp.high)
        result = calculate(apply(inp.calc, drivers))
        cm2s.append(result.cm2)
        margins.append(result.margin_after_ad)
        if result.period is not None:
            profits.append(result.period.operating_profit)
        if inp.cashflow is not None and i < capital_runs:
            flow = simulate(inp.cashflow, drivers)
            peaks.append(flow.peak_capital)
            not_recovered += flow.recovery_period is None

    capital = None
    if inp.cashflow is not None and peaks:
        over = None
        if inp.cashflow.available_capital is not None:
            limit = inp.cashflow.available_capital * (ONE - inp.cashflow.contingency_share)
            over = _share(sum(p > limit for p in peaks), len(peaks))
        capital = CapitalRisk(len(peaks), _spread(peaks), over, _share(not_recovered, len(peaks)))

    below_target = None
    if inp.target_margin is not None:
        below_target = _share(sum(m < inp.target_margin for m in margins), len(margins))
    return RiskResult(
        iterations=inp.iterations,
        seed=inp.seed,
        cm2=_spread(cm2s),
        margin=_spread(margins),
        profit=_spread(profits) if profits else None,
        probability_of_loss=_share(sum(c <= 0 for c in cm2s), len(cm2s)),
        probability_below_target=below_target,
        histogram=_histogram(cm2s),
        capital=capital,
    )
