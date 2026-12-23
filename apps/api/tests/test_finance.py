"""The financial engine: golden cases, invariants and each analysis."""

import ast
from decimal import Decimal as D
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from huntscout.modules.finance import cashflow, fees, inventory, risk, sensitivity
from huntscout.modules.finance.engine import calculate
from huntscout.modules.finance.present import unit_out
from huntscout.modules.finance.scenarios import apply
from huntscout.modules.finance.schema import CalcInput, Drivers, ScenarioSet

# The worked example in docs/09-financial-spec.md. Illustrative inputs, not real quotes.
GOLDEN = {
    "fulfilment": "FBA",
    "price": "29.99",
    "order_qty": 1000,
    "unit": {"manufacturing": "5.00", "packaging": "0.60", "prep": "0.25"},
    "shipment": {
        "freight_insurance": "1100",
        "brokerage": "150",
        "inspection": "300",
        "mpf": "33.58",
        "hmf": "7.00",
    },
    "duty": {"ad_valorem_rate": "0.40", "source": "user_assumption"},
    "amazon": {
        "referral_rate": "0.15",
        "referral_min": "0.30",
        "fulfilment_fee": "5.00",
        "storage_per_unit": "0.12",
        "inbound_per_unit": "0.30",
    },
    "returns": {"rate": "0.05", "resellable_share": "0.50", "processing_fee": "0"},
    "ads": {"tacos": "0.12"},
    "launch_fixed": "3000",
}


# Results carry 34 digits; sums made in a test's own context can differ in the last ones.
TINY = D("1e-20")


def golden(**changes: object) -> CalcInput:
    return CalcInput.model_validate({**GOLDEN, **changes})


def test_golden_example_matches_the_spec_to_the_last_digit():
    r = calculate(golden())
    assert r.dutiable_value == D("5.60")
    assert r.duty == D("2.24")
    assert r.landed == D("9.68058")
    assert r.referral == D("4.4985")
    assert r.referral_refund == D("3.5988")
    assert r.return_loss == D("1.0775455")
    assert r.cm1 == D("9.3133745")
    assert r.ad == D("3.5988")
    assert r.cm2 == D("5.7145745")
    assert r.breakeven_units == 525
    assert r.warnings == ()


def test_golden_example_is_rounded_half_up_for_output():
    inp = golden()
    out = unit_out(inp, calculate(inp))
    assert out.landed_unit_cost == "9.68"
    assert out.precise["landed"] == "9.6806"
    assert out.contribution_pre_ad == "9.31"
    assert out.contribution_after_ad == "5.71"
    assert out.margin_after_ad == "0.1905"
    assert out.breakeven_tacos == "0.3105"
    assert out.unit_roi == "0.5903"
    assert out.order_cost == "9680.58"
    assert out.breakdown[0].key == "price"
    assert {line.key for line in out.breakdown} >= {"referral", "returns", "ads", "shipment"}


def test_floats_and_bad_values_are_refused():
    for bad in (29.99, True, "abc", "NaN", "Infinity", "-1", "1e13", "0.12345678901"):
        with pytest.raises(ValidationError):
            golden(price=bad)
    with pytest.raises(ValidationError):
        golden(order_qty=0)
    with pytest.raises(ValidationError):
        golden(ads={"tacos": "1.2"})
    with pytest.raises(ValidationError):
        golden(ads={"tacos": "0.1", "acos": "0.3", "ad_share": "0.4"})
    with pytest.raises(ValidationError):
        golden(unknown_field="1")


def test_period_profit_levels():
    r = calculate(
        golden(
            period={
                "units": "300",
                "fixed_operating": "400",
                "launch_amortisation": "250",
                "interest": "50",
                "income_tax_rate": "0.21",
            }
        )
    )
    assert r.period is not None
    operating = D("5.7145745") * 300 - 400 - 250
    assert r.period.operating_profit == operating
    assert r.period.income_tax == (operating - 50) * D("0.21")
    assert r.period.net_profit == operating - 50 - (operating - 50) * D("0.21")
    # Fixed operating cost joins launch cost in the break-even.
    assert r.breakeven_units == 595


def test_undefined_ratios_are_none_not_numbers():
    r = calculate(golden(price="9.00"))
    assert r.cm2 < 0
    assert r.breakeven_units is None
    assert "price_below_variable_cost" in r.warnings


def test_acos_with_ad_share_gives_tacos():
    r = calculate(golden(ads={"acos": "0.30", "ad_share": "0.40"}))
    assert r.tacos == D("0.12")
    assert r.cm2 == D("5.7145745")


@pytest.mark.parametrize(
    "price,basis,expected",
    [
        ("10.00", "whole", "0.80"),
        ("10.01", "whole", "1.5015"),
        ("200.00", "portion", "30.00"),
        ("250.00", "portion", "35.00"),
        ("300.00", "portion", "40.00"),
    ],
)
def test_referral_tiers(price, basis, expected):
    tiers = {
        "whole": [{"up_to": "10.00", "rate": "0.08"}, {"up_to": None, "rate": "0.15"}],
        "portion": [{"up_to": "200.00", "rate": "0.15"}, {"up_to": None, "rate": "0.10"}],
    }[basis]
    r = calculate(
        golden(
            price=price,
            amazon={"referral_tiers": tiers, "referral_tier_basis": basis, "referral_min": "0.30"},
        )
    )
    assert r.referral == D(expected)


def test_referral_minimum_and_tier_validation():
    r = calculate(golden(price="1.50"))
    assert r.referral == D("0.30")
    assert "referral_minimum_applied" in r.warnings
    with pytest.raises(ValidationError):
        golden(amazon={"referral_tiers": [{"up_to": "10", "rate": "0.08"}]})
    with pytest.raises(ValidationError):
        golden(
            amazon={
                "referral_tiers": [
                    {"up_to": "20", "rate": "0.1"},
                    {"up_to": "10", "rate": "0.1"},
                    {"up_to": None, "rate": "0.1"},
                ]
            }
        )


@pytest.mark.parametrize(
    "manufacturing,expected_mpf",
    [("5.00", "33.58"), ("50.00", "175.2784"), ("500.00", "651.50")],
)
def test_customs_fees_come_from_the_tariff_set_when_not_entered(manufacturing, expected_mpf):
    customs = {
        "mpf_rate": "0.003464",
        "mpf_min": "33.58",
        "mpf_max": "651.50",
        "hmf_rate": "0.00125",
    }
    base = golden(
        unit={"manufacturing": manufacturing, "packaging": "0.60"},
        shipment={"freight_insurance": "1100"},
        customs=customs,
    )
    r = calculate(base)
    entry_value = (D(manufacturing) + D("0.60")) * 1000
    assert r.mpf == D(expected_mpf)
    assert r.hmf == entry_value * D("0.00125")
    by_air = calculate(
        base.model_copy(update={"customs": base.customs.model_copy(update={"transport": "air"})})
    )
    assert by_air.hmf == 0
    assert "no_mpf" in calculate(golden(shipment={})).warnings


def test_duty_components_stack_and_only_dutiable_value_is_taxed():
    r = calculate(
        golden(
            unit={
                "manufacturing": "5.00",
                "packaging": "0.60",
                "packaging_dutiable": "0.10",
                "assists": "0.40",
            },
            duty={
                "components": [
                    {"kind": "base", "label": "MFN", "rate": "0.034"},
                    {"kind": "section_301", "label": "Section 301", "rate": "0.25"},
                ],
                "specific_per_unit": "0.05",
            },
        )
    )
    assert r.dutiable_value == D("5.50")
    assert r.duty == D("5.50") * D("0.284") + D("0.05")
    assert [line.label for line in r.lines if line.key.startswith("duty")] == [
        "MFN",
        "Section 301",
        "Specific duty",
    ]
    assert "no_duty" in calculate(golden(duty={})).warnings


def test_fbm_replaces_fba_fees():
    r = calculate(
        golden(
            fulfilment="FBM",
            fbm={"pick_pack": "1.00", "shipping": "4.50", "storage_per_unit": "0.05"},
        )
    )
    assert (r.fulfilment, r.storage, r.inbound) == (D("5.50"), D("0.05"), D(0))


money = st.decimals(min_value=D("0"), max_value=D("500"), places=2)
rate = st.decimals(min_value=D("0"), max_value=D("1"), places=3)


@st.composite
def inputs(draw) -> CalcInput:
    return CalcInput.model_validate(
        {
            "price": draw(st.decimals(min_value=D("1"), max_value=D("500"), places=2)),
            "order_qty": draw(st.integers(min_value=1, max_value=20000)),
            "unit": {
                "manufacturing": draw(money),
                "packaging": draw(money),
                "prep": draw(money),
                "other_variable": draw(money),
            },
            "shipment": {
                "freight_insurance": draw(money),
                "brokerage": draw(money),
                "mpf": draw(money),
            },
            "duty": {"ad_valorem_rate": draw(rate)},
            "amazon": {
                "referral_rate": draw(rate),
                "referral_min": draw(money),
                "fulfilment_fee": draw(money),
                "storage_per_unit": draw(money),
            },
            "returns": {
                "rate": draw(rate),
                "resellable_share": draw(rate),
                "processing_fee": draw(money),
            },
            "ads": {"tacos": draw(rate)},
            "period": {"units": draw(st.integers(min_value=0, max_value=5000))},
        }
    )


COST_PATHS = [
    ("unit", "manufacturing"),
    ("unit", "packaging"),
    ("unit", "prep"),
    ("unit", "other_variable"),
    ("shipment", "freight_insurance"),
    ("shipment", "brokerage"),
    ("shipment", "mpf"),
    ("amazon", "fulfilment_fee"),
    ("amazon", "storage_per_unit"),
    ("amazon", "referral_min"),
    ("returns", "processing_fee"),
]


@given(
    inputs(),
    st.sampled_from(COST_PATHS),
    st.decimals(min_value=D("0.01"), max_value=D("50"), places=2),
)
@settings(max_examples=200, deadline=None)
def test_more_cost_never_raises_profit(inp, path, extra):
    section, name = path
    part = getattr(inp, section)
    more = inp.model_copy(
        update={section: part.model_copy(update={name: getattr(part, name) + extra})}
    )
    assert calculate(more).cm2 <= calculate(inp).cm2


@given(inputs())
@settings(max_examples=200, deadline=None)
def test_breakdown_adds_up_exactly_and_ratios_are_consistent(inp):
    r = calculate(inp)
    assert sum(line.amount for line in r.lines) == pytest.approx(r.cm2, abs=TINY)
    assert r.cm1 - r.ad == pytest.approx(r.cm2, abs=TINY)
    assert r.margin_after_ad * r.price == pytest.approx(r.cm2, abs=D("1e-20"))
    assert (r.breakeven_units is None) == (r.cm2 <= 0)
    if r.breakeven_units is not None:
        assert r.breakeven_units * r.cm2 >= inp.launch_fixed


@given(inputs())
@settings(max_examples=100, deadline=None)
def test_default_scenarios_are_ordered_when_selling_above_cost(inp):
    scenarios = ScenarioSet()
    base = calculate(inp)
    # Below cost a higher return rate can help (the unit comes back worth more than it sold
    # for), so the ordering is only claimed for a viable product.
    if base.price < base.landed + base.referral or base.cm2 <= 0:
        return
    low = calculate(apply(inp, scenarios.conservative))
    high = calculate(apply(inp, scenarios.optimistic))
    assert low.cm2 <= base.cm2 <= high.cm2


def test_scenario_drivers_change_only_what_they_name():
    inp = golden(period={"units": "300"})
    changed = apply(
        inp,
        Drivers(
            price_pct=D("-0.10"),
            volume_pct=D("-0.35"),
            manufacturing_pct=D("0.08"),
            freight_pct=D("0.30"),
            tacos_points=D("0.05"),
            duty_points=D("0.10"),
            return_points=D("0.03"),
        ),
    )
    assert changed.price == D("26.991")
    assert changed.unit.manufacturing == D("5.40")
    assert changed.shipment.freight_insurance == D("1430")
    assert changed.shipment.brokerage == D("150")
    assert changed.ads.effective_tacos() == D("0.17")
    assert sum(c.rate for c in changed.duty.stack()) == D("0.50")
    assert changed.returns.rate == D("0.08")
    assert changed.period is not None and changed.period.units == D("195")
    assert apply(inp, Drivers()).model_dump() == {
        **inp.model_dump(),
        "ads": {"tacos": D("0.12"), "acos": None, "ad_share": None},
    }
    # Rates stay inside their bounds, and duty cannot go below zero.
    floor = apply(inp, Drivers(tacos_points=D("-1"), duty_points=D("-5"), return_points=D("-1")))
    assert floor.ads.effective_tacos() == 0
    assert sum(c.rate for c in floor.duty.stack()) == 0
    assert floor.returns.rate == 0


def test_tornado_is_sorted_by_effect_and_matches_single_driver_runs():
    inp = golden(period={"units": "300"})
    scenarios = ScenarioSet()
    bars = sensitivity.tornado(inp, scenarios.conservative, scenarios.optimistic)
    assert [bar.driver for bar in bars][0] == "volume_pct"
    swings = [bar.swing for bar in bars]
    assert swings == sorted(swings, reverse=True)
    price_bar = next(bar for bar in bars if bar.driver == "price_pct")
    assert price_bar.cm2_low == calculate(apply(inp, Drivers(price_pct=D("-0.10")))).cm2
    without_period = sensitivity.tornado(golden(), scenarios.conservative, scenarios.optimistic)
    assert without_period[0].driver == "price_pct"
    assert all(bar.profit_low is None for bar in without_period)


def test_break_even_levels_bring_contribution_to_zero():
    inp = golden(period={"units": "300", "fixed_operating": "500"})
    found = {c.driver: c for c in sensitivity.crossings(inp)}
    assert set(found) == set(sensitivity.DRIVERS)
    for driver, crossing in found.items():
        result = calculate(apply(inp, sensitivity.drivers(**{driver: crossing.delta})))
        if driver == "volume_pct":
            assert result.period is not None
            assert abs(result.period.operating_profit) < D("0.001")
        else:
            assert abs(result.cm2) < D("0.000001")
    # Break-even TACoS is CM1 over price, and break-even volume covers the fixed cost.
    assert found["tacos_points"].level == pytest.approx(D("9.3133745") / D("29.99"), abs=D("1e-8"))
    assert found["volume_pct"].level == pytest.approx(D("500") / D("5.7145745"), abs=D("1e-6"))
    assert "volume_pct" not in {c.driver for c in sensitivity.crossings(golden())}
    # With no fixed costs, profit is zero only at zero sales. That is not reported as a break-even.
    no_fixed = golden(period={"units": "300"})
    assert "volume_pct" not in {c.driver for c in sensitivity.crossings(no_fixed)}
    # A driver that cannot reach break-even inside its range is left out, not invented.
    cheap_freight = golden(shipment={"freight_insurance": "1"})
    assert "freight_pct" not in {c.driver for c in sensitivity.crossings(cheap_freight)}


def test_grid_rows_follow_y_and_columns_follow_x():
    inp = golden()
    xs, ys = (D("-0.1"), D("0"), D("0.1")), (D("0"), D("0.05"))
    cells = sensitivity.grid(inp, "price_pct", xs, "tacos_points", ys)
    assert (len(cells), len(cells[0])) == (2, 3)
    assert cells[0][1].cm2 == D("5.7145745")
    expected = calculate(apply(inp, Drivers(price_pct=D("0.1"), tacos_points=D("0.05"))))
    assert cells[1][2].cm2 == expected.cm2
    assert cells[0][0].profit is None


def flow(**changes: object) -> cashflow.CashflowInput:
    base = {
        "calc": GOLDEN,
        "horizon": 12,
        "units_per_period": "300",
        "production_periods": 1,
        "transit_periods": 1,
        "checkin_periods": 0,
        "payout_delay_periods": 1,
    }
    return cashflow.CashflowInput.model_validate({**base, **changes})


def test_cash_timeline_follows_the_order_schedule():
    result = cashflow.simulate(flow(ramp=[], deposit_share="0.30"))
    rows = result.rows
    goods = D("5.60") * 1000
    # Period 0: deposit and launch cost. Period 1: balance, freight and inspection.
    assert rows[0].supplier == goods * D("0.30")
    assert rows[0].fixed == D("3000")
    assert rows[1].supplier == goods * D("0.70")
    assert rows[1].freight == D("1400")
    # Period 2: duty, brokerage, customs fees and prep; stock arrives and sells.
    assert rows[2].duty_and_fees == D("2.24") * 1000 + D("150") + D("33.58") + D("7.00")
    assert rows[2].other == D("0.25") * 1000
    assert [r.units_sold for r in rows[:4]] == [0, 0, 300, 300]
    assert rows[2].cash_in == 0 and rows[3].cash_in > 0
    assert rows[0].units_on_order == 1000 and rows[2].units_on_order == 0
    assert result.orders_placed == 1
    assert result.initial_capital == sum(r.cash_out for r in rows[:3])
    assert result.peak_capital == -min(r.low_point for r in rows)
    assert result.trough_period == 3
    assert result.lost_sales > 0


@given(
    st.integers(min_value=1, max_value=30),
    st.integers(min_value=0, max_value=3),
    st.integers(min_value=0, max_value=3),
    st.integers(min_value=0, max_value=2),
    st.decimals(min_value=D("0"), max_value=D("1"), places=2),
    st.decimals(min_value=D("0"), max_value=D("900"), places=0),
    st.booleans(),
)
@settings(max_examples=120, deadline=None)
def test_cash_and_balance_sheet_reconcile_with_unit_profit(
    horizon, production, transit, delay, reserve, demand, reorder
):
    """Cash + inventory + receivables - payables always equals the profit earned so far."""
    inp = flow(
        horizon=horizon,
        production_periods=production,
        transit_periods=transit,
        payout_delay_periods=delay,
        reserve_share=str(reserve),
        units_per_period=str(demand),
        fixed_per_period="120",
        reorder={"enabled": reorder, "qty": 600, "safety_stock": "50"},
    )
    result = cashflow.simulate(inp)
    last = result.rows[-1]
    earned = result.units_sold * result.unit.cm2 - D("3000") - D("120") * horizon
    assert last.cumulative + last.working_capital == pytest.approx(earned, abs=D("1e-15"))
    assert result.ending_cash == pytest.approx(sum(r.net for r in result.rows), abs=TINY)
    assert all(r.units_on_hand >= 0 and r.lost_sales >= 0 for r in result.rows)


def test_reorders_keep_stock_and_recovery_is_reported():
    without = cashflow.simulate(flow(horizon=18))
    with_reorder = cashflow.simulate(flow(horizon=18, reorder={"enabled": True}))
    assert with_reorder.orders_placed > 1
    assert with_reorder.lost_sales < without.lost_sales
    assert without.recovery_period is not None and without.cash_roi is not None
    assert without.rows[without.recovery_period].cumulative >= 0
    short = cashflow.simulate(flow(horizon=3))
    assert short.recovery_period is None
    no_sales = cashflow.simulate(flow(units_per_period="0"))
    assert no_sales.units_sold == 0 and no_sales.ending_cash < 0


def test_budget_gate_uses_the_conservative_case_and_a_contingency():
    scenarios = ScenarioSet()
    inp = flow(available_capital="16000", contingency_share="0.15")
    conservative = cashflow.simulate(inp, scenarios.conservative)
    base = cashflow.simulate(inp)
    assert conservative.peak_capital > base.peak_capital
    gate = cashflow.budget_gate(inp, conservative)
    assert gate is not None
    assert gate.limit == D("13600")
    assert gate.passes == (conservative.peak_capital <= D("13600"))
    assert cashflow.budget_gate(flow(), conservative) is None


@pytest.mark.parametrize(
    "level,z",
    [("0.5", "0"), ("0.90", "1.2816"), ("0.95", "1.6449"), ("0.99", "2.3263"), ("0.999", "3.0902")],
)
def test_service_level_gives_the_normal_quantile(level, z):
    assert round(inventory.z_score(D(level)), 4) == D(z)


def test_safety_stock_and_reorder_point():
    result = inventory.plan(
        inventory.InventoryInput.model_validate(
            {
                "daily_demand": "10",
                "demand_std": "3",
                "lead_time_days": "45",
                "lead_time_std": "5",
                "z": "1.65",
                "available_units": "600",
                "annual_cogs": "36000",
                "average_inventory_cost": "9000",
            }
        )
    )
    variance = D(45) * 9 + D(100) * 25
    assert result.safety_stock == pytest.approx(D("1.65") * variance.sqrt(), abs=TINY)
    assert result.reorder_point == pytest.approx(450 + result.safety_stock, abs=TINY)
    assert result.days_of_cover == 60
    assert result.turnover == 4
    with pytest.raises(ValidationError):
        inventory.InventoryInput.model_validate({"daily_demand": "1", "lead_time_days": "1"})


def test_risk_simulation_is_reproducible_and_bounded():
    inp = risk.RiskInput.model_validate(
        {
            "calc": {**GOLDEN, "period": {"units": "300"}},
            "iterations": 400,
            "seed": 7,
            "target_margin": "0.18",
        }
    )
    first, again = risk.run(inp), risk.run(inp)
    assert first == again
    other = risk.run(inp.model_copy(update={"seed": 8}))
    assert other.cm2.mean != first.cm2.mean
    assert first.cm2.p5 <= first.cm2.p25 <= first.cm2.p50 <= first.cm2.p75 <= first.cm2.p95
    assert 0 <= first.probability_of_loss <= 1
    assert first.probability_below_target is not None and 0 < first.probability_below_target < 1
    assert sum(first.histogram.counts) == 400
    assert first.profit is not None and first.capital is None
    # The draws stay inside the conservative and optimistic cases.
    scenarios = ScenarioSet()
    low = calculate(apply(inp.calc, scenarios.conservative)).cm2
    high = calculate(apply(inp.calc, scenarios.optimistic)).cm2
    assert low <= first.cm2.p5 and first.cm2.p95 <= high


def test_risk_with_no_spread_returns_the_base_case_and_capital_risk():
    same = Drivers()
    inp = risk.RiskInput.model_validate(
        {
            "calc": GOLDEN,
            "low": same,
            "high": same,
            "iterations": 100,
            "cashflow": flow(available_capital="5000").model_dump(),
        }
    )
    result = risk.run(inp)
    assert result.cm2.p5 == result.cm2.p95 == D("5.7145745")
    assert result.histogram.counts == (100,)
    assert result.probability_of_loss == 0
    assert result.capital is not None
    assert result.capital.probability_over_budget == 1
    assert result.capital.peak_capital.p50 == cashflow.simulate(flow()).peak_capital


# A made-up fee table with the shape of a real one. The values are not Amazon's.
TABLE = fees.FulfilmentTable.model_validate(
    {
        "dimensional_divisor": "139",
        "surcharge_rate": "0.10",
        "size_tiers": [
            {
                "key": "small",
                "label": "Small",
                "max_weight_lb": "1",
                "max_longest_in": "15",
                "max_median_in": "12",
                "max_shortest_in": "0.75",
            },
            {
                "key": "large",
                "label": "Large",
                "max_weight_lb": "20",
                "max_longest_in": "18",
                "max_median_in": "14",
                "max_shortest_in": "8",
                "weight_basis": "greater_of_unit_and_dimensional",
            },
            {
                "key": "bulky",
                "label": "Bulky",
                "max_weight_lb": "50",
                "max_length_girth_in": "130",
                "weight_basis": "greater_of_unit_and_dimensional",
                "dimensional_min_side_in": "2",
                "storage_class": "oversize",
            },
        ],
        "rates": [
            {"size_tier": "small", "price_below": "10", "weight_max_lb": "1", "fee": "2.00"},
            {
                "size_tier": "small",
                "price_from": "10",
                "price_up_to": "50",
                "weight_max_lb": "1",
                "fee": "3.00",
            },
            {"size_tier": "small", "price_above": "50", "weight_max_lb": "1", "fee": "3.50"},
            {"size_tier": "large", "weight_max_lb": "1", "fee": "4.00"},
            {"size_tier": "large", "weight_max_lb": "3", "fee": "6.00"},
            {
                "size_tier": "large",
                "fee": "7.00",
                "increment_fee": "0.08",
                "increment_lb": "0.25",
                "increment_above_lb": "3",
            },
            {"size_tier": "large", "product_type": "apparel", "fee": "9.00"},
        ],
    }
)


def package(length: str, width: str, height: str, weight: str) -> fees.Package:
    return fees.Package.model_validate(
        {"length_in": length, "width_in": width, "height_in": height, "weight_lb": weight}
    )


@pytest.mark.parametrize(
    "dims,price,expected_tier,expected_fee",
    [
        (("10", "6", "0.5", "0.4"), "9.99", "small", "2.00"),
        (("10", "6", "0.5", "0.4"), "10.00", "small", "3.00"),
        (("10", "6", "0.5", "0.4"), "50.00", "small", "3.00"),
        (("10", "6", "0.5", "0.4"), "50.01", "small", "3.50"),
        # Too thick for small: the sides are sorted, so orientation does not matter.
        (("1", "10", "6", "0.4"), "20", "large", "4.00"),
        # Light but large: dimensional weight 18*14*8/139 = 14.5 lb decides the rate (47 steps).
        (("18", "14", "8", "2"), "20", "large", "10.76"),
        # 3.35 lb: two started quarter-pounds above 3 lb.
        (("10", "6", "2", "3.35"), "20", "large", "7.16"),
    ],
)
def test_fulfilment_fee_lookup(dims, price, expected_tier, expected_fee):
    result = fees.fulfilment_fee(TABLE, package(*dims), D(price))
    assert result.size_tier == expected_tier
    # The table's 10% surcharge is applied to the looked-up fee.
    assert result.fee == D(expected_fee) * D("1.10")


def test_fulfilment_fee_reports_missing_rates_instead_of_guessing():
    apparel = fees.fulfilment_fee(TABLE, package("10", "6", "2", "1"), D("20"), "apparel")
    assert apparel.fee == D("9.90")
    with pytest.raises(fees.NoRate, match="no standard rate for Bulky"):
        fees.fulfilment_fee(TABLE, package("30", "20", "10", "30"), D("20"))
    with pytest.raises(fees.NoRate, match="larger than every size tier"):
        fees.fulfilment_fee(TABLE, package("100", "40", "40", "30"), D("20"))
    with pytest.raises(fees.NoRate, match="no apparel rate for Small"):
        fees.fulfilment_fee(TABLE, package("10", "6", "0.5", "0.4"), D("20"), "apparel")
    bulky = TABLE.size_tiers[2]
    thin = package("40", "20", "1", "5")
    assert fees.dimensional_weight(TABLE, bulky, thin) == pytest.approx(D(1600) / 139, abs=TINY)


def test_table_validation_and_storage():
    with pytest.raises(ValidationError, match="unknown size tiers"):
        fees.FulfilmentTable.model_validate(
            {
                "dimensional_divisor": "139",
                "size_tiers": [{"key": "small", "label": "Small"}],
                "rates": [{"size_tier": "huge", "fee": "1"}],
            }
        )
    storage = fees.StorageTable.model_validate(
        {
            "rates": [
                {"months": [1, 2, 3, 4, 5, 6, 7, 8, 9], "per_cubic_foot": "0.80"},
                {"months": [10, 11, 12], "per_cubic_foot": "2.40"},
            ]
        }
    )
    box = package("12", "12", "12", "2")
    assert fees.storage_per_unit(storage, box, "standard", {9: D("1"), 10: D("0.5")}) == D("2.00")
    with pytest.raises(fees.NoRate):
        fees.storage_per_unit(storage, box, "oversize", {1: D("1")})
    referral = fees.ReferralTable.model_validate(
        {
            "categories": [
                {"key": "home", "label": "Home", "tiers": [{"up_to": None, "rate": "0.15"}]}
            ]
        }
    )
    assert fees.referral_category(referral, "home").minimum == 0
    with pytest.raises(fees.NoRate):
        fees.referral_category(referral, "toys")


def test_the_engine_stays_pure():
    """finance imports nothing that reaches a network, a database or a clock."""
    allowed = {
        "decimal",
        "dataclasses",
        "typing",
        "collections",
        "functools",
        "random",
        "pydantic",
        "huntscout",
    }
    package_dir = Path(fees.__file__).parent
    for source in package_dir.glob("*.py"):
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            for name in names:
                assert name.split(".")[0] in allowed, f"{source.name} imports {name}"
                if name.startswith("huntscout"):
                    assert name.startswith("huntscout.modules.finance"), f"{source.name}: {name}"
