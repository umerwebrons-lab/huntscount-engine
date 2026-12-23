"""The scoring engine: gates, dimensions, unknowns, confidence and the order of results."""

from decimal import Decimal as D
from typing import Literal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from huntscout.modules.scoring import engine
from huntscout.modules.scoring.engine import Gate, Metric
from huntscout.modules.scoring.profile import PROFILE_V1, Curve, curve

P = PROFILE_V1


def metric(
    value: str, data_class: str = "observed", age: int | None = 0, sources: int = 2
) -> Metric:
    return Metric(D(value), data_class, age, sources)


def full(**changes: Metric) -> dict[str, Metric]:
    """Every metric of the profile, fresh, observed and seen by two sources."""
    values = {
        "monthly_units": metric("600"),
        "demand_trend": metric("0"),
        "cost_headroom": metric("0.25"),
        "unit_profit": metric("5"),
        "reviews": metric("300"),
        "revenue_per_review": metric("30"),
        "top_brand_share": metric("0.4"),
        "rating": metric("4.3"),
        "quote_fit": metric("1.0"),
        "price_volatility": metric("0.08"),
        "rank_volatility": metric("0.3"),
        "compliance_burden": metric("1", age=None),
        "recalls": metric("2"),
        "first_order_share": metric("0.35"),
    }
    values.update(changes)
    return values


def core() -> dict[str, Metric]:
    """What a fresh catalog can know: no quotes, no history, no compliance check."""
    keep = (
        "monthly_units",
        "cost_headroom",
        "unit_profit",
        "reviews",
        "revenue_per_review",
        "rating",
        "first_order_share",
    )
    return {key: value for key, value in full().items() if key in keep}


def dimension(result: engine.Result, key: str) -> engine.DimensionScore:
    return next(d for d in result.dimensions if d.key == key)


# --- curves --------------------------------------------------------------------------------


def test_a_curve_joins_its_points_with_straight_lines_and_is_flat_outside() -> None:
    margin = curve(("0.05", 0), ("0.15", 50), ("0.25", 80), ("0.35", 100))
    assert margin.at(D("0.01")) == 0
    assert margin.at(D("0.05")) == 0
    assert margin.at(D("0.10")) == 25
    assert margin.at(D("0.15")) == 50
    assert margin.at(D("0.20")) == 65
    assert margin.at(D("0.35")) == 100
    assert margin.at(D("9")) == 100
    assert margin.rising
    assert not curve(("0", 100), ("10", 0)).rising


@pytest.mark.parametrize(
    "points",
    [
        ((D(1), D(10)),),
        ((D(2), D(10)), (D(1), D(20))),
        ((D(1), D(10)), (D(1), D(20))),
        ((D(1), D(-1)), (D(2), D(20))),
        ((D(1), D(10)), (D(2), D(101))),
    ],
)
def test_a_curve_that_makes_no_sense_is_refused(points: tuple[tuple[D, D], ...]) -> None:
    with pytest.raises(ValueError):
        Curve(points)


@given(st.decimals(min_value=-1000, max_value=100000, allow_nan=False, allow_infinity=False))
def test_every_curve_of_the_profile_stays_between_0_and_100(value: D) -> None:
    for spec in (m for d in P.dimensions for m in d.metrics):
        assert 0 <= spec.curve.at(value) <= 100


def test_the_profile_adds_up() -> None:
    assert sum(d.weight for d in P.dimensions) == 1
    for d in P.dimensions:
        assert sum(m.weight for m in d.metrics) == 1
    assert not P.calibrated
    assert "uncalibrated" in P.version


# --- the total and its range ---------------------------------------------------------------


def test_everything_known_gives_one_number_with_no_range() -> None:
    result = engine.score(P, full())
    assert result.status == "ranked"
    assert result.known_weight == 1
    assert result.low == result.score == result.high
    # Worked by hand from the curves: demand 69, profitability 62, competition 68.75,
    # differentiation 55, sourcing 50, stability 72.5, compliance 64.5, capital 80.
    assert dimension(result, "demand").points == D("69.0")
    assert dimension(result, "profitability").points == D("62.0")
    assert dimension(result, "competition").points == D("68.8")
    assert dimension(result, "differentiation").points == D("55.0")
    assert dimension(result, "sourcing").points == D("50.0")
    assert dimension(result, "stability").points == D("72.5")
    assert dimension(result, "compliance").points == D("64.5")
    assert dimension(result, "capital").points == D("80.0")
    assert result.score == D("64.1")


def test_an_unknown_dimension_is_never_guessed_and_widens_the_range() -> None:
    result = engine.score(P, core())
    assert result.status == "ranked"
    assert result.known_weight == D("0.75")
    for key in ("sourcing", "stability", "compliance"):
        unknown = dimension(result, key)
        assert unknown.points is None
        assert unknown.confidence is None
        assert unknown.missing
    # The unknown quarter counts as 0 at the low end, 35 in the headline, 100 at the high end.
    assert result.high - result.low == D("25.0")
    assert result.score - result.low == D("8.8")  # 0.25 x 35, rounded
    assert result.low < result.score < result.high


def test_a_missing_optional_metric_lowers_confidence_not_points() -> None:
    whole = engine.score(P, full())
    without = full()
    del without["demand_trend"]
    partial = engine.score(P, without)
    demand = dimension(partial, "demand")
    # Units alone: 600 a month is 75 points; the trend no longer pulls it to 69.
    assert demand.points == D("75.0")
    assert demand.completeness == D("0.700")
    assert demand.missing == ("demand_trend",)
    assert demand.confidence is not None
    assert demand.confidence < (dimension(whole, "demand").confidence or 0)


def test_without_a_required_metric_the_dimension_is_unknown() -> None:
    values = full()
    del values["reviews"]
    competition = dimension(engine.score(P, values), "competition")
    assert competition.points is None
    assert competition.metrics == ()
    assert "reviews" in competition.missing


@pytest.mark.parametrize("key", ["monthly_units", "cost_headroom", "unit_profit"])
def test_without_demand_or_profitability_nothing_is_ranked(key: str) -> None:
    values = full()
    del values[key]
    result = engine.score(P, values)
    assert result.status == "insufficient_evidence"
    assert result.rank_value is None
    assert result.known_weight == D("0.80")


def test_too_little_known_weight_is_not_ranked() -> None:
    values = core()
    del values["reviews"]  # competition unknown: 0.60 known
    result = engine.score(P, values)
    assert result.known_weight == D("0.60")
    assert result.status == "insufficient_evidence"
    assert result.rank_value is None


def test_a_metric_the_profile_does_not_know_is_refused() -> None:
    with pytest.raises(ValueError, match="does not know"):
        engine.score(P, full(made_up=metric("1")))


def test_a_data_class_that_cannot_be_scored_is_refused() -> None:
    with pytest.raises(ValueError, match="mock"):
        engine.score(P, full(rating=metric("4.3", "mock")))


# --- gates ---------------------------------------------------------------------------------


def test_a_gate_keeps_a_result_out_of_the_order_whatever_it_scores() -> None:
    best = full(monthly_units=metric("3000"), cost_headroom=metric("0.45"))
    excluded = engine.score(P, best, [Gate("no_margin", "excluded", "No room at this price.")])
    assert excluded.status == "excluded"
    assert excluded.rank_value is None
    assert excluded.score > 60

    blocked = engine.score(
        P,
        best,
        [
            Gate("no_margin", "excluded", "No room at this price."),
            Gate("regulated", "blocked", "Children's product."),
        ],
    )
    assert blocked.status == "blocked"
    assert blocked.rank_value is None
    assert [g.key for g in blocked.gates] == ["no_margin", "regulated"]


# --- confidence ----------------------------------------------------------------------------


def test_confidence_is_full_only_for_fresh_observed_evidence_from_two_sources() -> None:
    result = engine.score(P, full())
    assert result.confidence == 1
    assert result.band == "high"


def test_confidence_follows_class_freshness_and_corroboration() -> None:
    def rating_confidence(value: Metric) -> D:
        return dimension(engine.score(P, full(rating=value)), "differentiation").confidence or D(0)

    assert rating_confidence(metric("4.3")) == 1
    assert rating_confidence(metric("4.3", sources=1)) == D("0.850")
    assert rating_confidence(metric("4.3", "user_supplied")) == D("0.850")
    assert rating_confidence(metric("4.3", "provider_estimate")) == D("0.650")
    assert rating_confidence(metric("4.3", "assumption")) == D("0.300")
    # A rating counts half after 30 days, a quarter after 60.
    assert rating_confidence(metric("4.3", age=30)) == D("0.500")
    assert rating_confidence(metric("4.3", age=60)) == D("0.250")
    assert rating_confidence(metric("4.3", "provider_estimate", age=30, sources=1)) == D("0.276")


def test_price_based_evidence_ages_twice_as_fast() -> None:
    aged = engine.score(P, full(first_order_share=metric("0.35", age=14)))
    assert dimension(aged, "capital").confidence == D("0.500")


def test_evidence_that_does_not_age_keeps_its_confidence() -> None:
    result = engine.score(P, full(compliance_burden=metric("1", age=None), recalls=metric("2")))
    assert dimension(result, "compliance").confidence == 1


def test_confidence_bands() -> None:
    assert engine.band_of(P, D("0.70")) == "high"
    assert engine.band_of(P, D("0.699")) == "medium"
    assert engine.band_of(P, D("0.45")) == "medium"
    assert engine.band_of(P, D("0.449")) == "low"


def test_confidence_does_not_change_the_score() -> None:
    sure = engine.score(P, full())
    unsure = engine.score(
        P, {key: Metric(m.value, "assumption", 90, 1) for key, m in full().items()}
    )
    assert unsure.score == sure.score
    assert (unsure.confidence or 0) < D("0.1")
    assert unsure.band == "low"


# --- the order -----------------------------------------------------------------------------


def test_the_order_weighs_the_score_by_the_evidence_behind_it() -> None:
    sure = engine.score(P, full())
    assert sure.rank_value == D("64.078")  # confidence 1: the unrounded score itself
    estimates = {key: Metric(m.value, "provider_estimate", 0, 1) for key, m in full().items()}
    unsure = engine.score(P, estimates)
    # 0.65 x 0.85 = 0.5525 confidence; 64.0775 x (0.7 + 0.3 x 0.5525) = 55.475.
    assert unsure.confidence == D("0.553")
    assert unsure.rank_value == D("55.475")


def test_low_risk_tolerance_lets_the_evidence_count_for_more() -> None:
    estimates = {key: Metric(m.value, "provider_estimate", 0, 1) for key, m in full().items()}
    low = engine.score(P, estimates, risk_tolerance="low")
    medium = engine.score(P, estimates, risk_tolerance="medium")
    high = engine.score(P, estimates, risk_tolerance="high")
    assert low.score == medium.score == high.score
    assert (low.rank_value or 0) < (medium.rank_value or 0) < (high.rank_value or 0)


def test_a_well_evidenced_result_can_outrank_a_higher_but_weaker_score() -> None:
    solid = engine.score(P, full())
    shaky = engine.score(
        P,
        {
            key: Metric(m.value, "assumption", 60, 1)
            for key, m in full(monthly_units=metric("1500")).items()
        },
    )
    assert shaky.score > solid.score
    listed = engine.order([("shaky", shaky), ("solid", solid)])
    assert listed == ["solid", "shaky"]


def test_only_ranked_results_are_ordered_and_ties_are_settled_the_same_way_every_time() -> None:
    one = engine.score(P, full())
    gated = engine.score(P, full(), [Gate("g", "excluded", "Out.")])
    assert engine.order([("b", one), ("gated", gated), ("a", one)]) == ["a", "b"]


# --- properties ----------------------------------------------------------------------------

values = st.decimals(min_value=0, max_value=20000, places=3, allow_nan=False, allow_infinity=False)
classes = st.sampled_from(sorted(P.class_weights))
metrics = st.builds(
    Metric,
    value=values,
    data_class=classes,
    age_days=st.one_of(st.none(), st.integers(min_value=0, max_value=720)),
    sources=st.integers(min_value=1, max_value=3),
)
keys = [m.key for d in P.dimensions for m in d.metrics]
anything = st.dictionaries(st.sampled_from(keys), metrics)


@given(anything)
def test_scores_ranges_and_confidence_stay_in_bounds(found: dict[str, Metric]) -> None:
    result = engine.score(P, found)
    assert 0 <= result.low <= result.score <= result.high <= 100
    assert result.confidence is None or 0 <= result.confidence <= 1
    assert (result.rank_value is not None) == (result.status == "ranked")
    if result.rank_value is not None:
        # The order uses the unrounded score, so allow for the rounding of the one shown.
        assert 0 <= result.rank_value <= result.score + D("0.05")
    for d in result.dimensions:
        assert d.points is None or 0 <= d.points <= 100


@given(anything)
def test_the_same_inputs_always_give_the_same_result(found: dict[str, Metric]) -> None:
    assert engine.score(P, found) == engine.score(P, dict(reversed(found.items())))


@given(anything, st.sampled_from(["excluded", "blocked"]))
def test_a_gate_always_wins(
    found: dict[str, Metric], outcome: Literal["excluded", "blocked"]
) -> None:
    result = engine.score(P, found, [Gate("g", outcome, "Stop.")])
    assert result.status == outcome
    assert result.rank_value is None


@given(anything, st.sampled_from(keys), metrics)
def test_learning_more_never_widens_the_range(
    found: dict[str, Metric], key: str, extra: Metric
) -> None:
    before = engine.score(P, found)
    after = engine.score(P, found | {key: extra})
    if key not in found:
        assert after.high - after.low <= before.high - before.low
        assert after.known_weight >= before.known_weight
