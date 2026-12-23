"""The cost ceiling: the most a unit may cost to land. Worked by hand, then checked as a rule.

The hand-worked case, at a price of 30.00 with a 15% referral fee, a 5.00 fulfilment fee,
0.10 of storage, 12% advertising, 5% returns (half resellable; Amazon keeps 20% of the
referral fee on a refund) and an 18% margin wanted:

    referral                 30.00 x 0.15                      = 4.50
    referral given back      4.50 - min(5.00, 0.20 x 4.50)     = 3.60
    returns, at a cost of L  0.05 x (30.00 - 3.60 - 0.5 L)     = 1.32 - 0.025 L
    advertising              30.00 x 0.12                      = 3.60
    profit after ads         30 - 4.50 - 5.00 - 0.10 - 3.60 - (1.32 - 0.025 L) - L
                                                               = 15.48 - 0.975 L
    margin wanted            30.00 x 0.18                      = 5.40
    highest cost             (15.48 - 5.40) / 0.975            = 10.338..., so 10.33
"""

from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from huntscout.modules.finance import fees
from huntscout.modules.finance.schema import ReferralTier
from huntscout.modules.research import economics
from huntscout.modules.research.economics import AmazonFees, Plan, cost_ceiling

D = Decimal
CENT = D("0.01")


def referral(rate="0.15", minimum="0.30"):
    return fees.ReferralCategory(
        key="home_kitchen",
        label="Home and Kitchen",
        tiers=(ReferralTier(up_to=None, rate=D(rate)),),
        minimum=D(minimum),
    )


def amazon(fulfilment="5.00", storage="0.10", rate="0.15"):
    return AmazonFees(referral(rate), D(fulfilment), None if storage is None else D(storage))


def plan(**changes):
    values = {
        "capital": D("15000"),
        "target_margin": D("0.18"),
        "ads_share": D("0.12"),
        "return_rate": D("0.05"),
        "first_order_units": 500,
        "landed_cost_share": None,
    }
    for name, value in changes.items():
        values[name] = value if isinstance(value, int) or value is None else D(value)
    return Plan(**values)


def test_the_ceiling_is_the_highest_cost_that_still_leaves_the_margin():
    found = cost_ceiling(D("30.00"), amazon(), plan())
    assert found.feasible
    assert (found.margin_ceiling, found.capital_ceiling) == (D("10.33"), D("30.00"))
    assert (found.ceiling, found.binding) == (D("10.33"), "margin")
    assert found.unit_profit == D("5.40825")
    assert found.margin_at_ceiling >= D("0.18")
    assert found.headroom.quantize(D("0.0001")) == D("0.3443")
    assert (found.first_order_units, found.first_order_cost) == (500, D("5165.00"))
    assert found.first_order_share.quantize(D("0.0001")) == D("0.3443")
    assert found.assumed is None


def test_the_steps_from_price_to_profit_add_up():
    found = cost_ceiling(D("30.00"), amazon(), plan())
    lines = {line.key: line.amount for line in found.lines}
    assert list(lines) == [
        "price",
        "referral",
        "fulfilment",
        "storage",
        "returns",
        "ads",
        "landed",
        "profit",
    ]
    assert lines == {
        "price": D("30.00"),
        "referral": D("-4.50"),
        "fulfilment": D("-5.00"),
        "storage": D("-0.10"),
        "returns": D("-1.06175"),
        "ads": D("-3.60"),
        "landed": D("-10.33"),
        "profit": D("5.40825"),
    }
    assert sum(amount for key, amount in lines.items() if key != "profit") == lines["profit"]


def test_one_cent_more_than_the_ceiling_misses_the_margin():
    found = cost_ceiling(D("30.00"), amazon(), plan())
    over = economics._run(D("30.00"), found.ceiling + CENT, amazon(), plan())
    assert over.margin_after_ad < D("0.18") <= found.margin_at_ceiling


def test_capital_sets_the_ceiling_when_a_first_order_would_not_fit():
    found = cost_ceiling(D("30.00"), amazon(), plan(capital="4000"))
    # 4,000 for 500 units is 8.00 a unit, below the 10.33 the margin would allow.
    assert (found.margin_ceiling, found.capital_ceiling) == (D("10.33"), D("8.00"))
    assert (found.ceiling, found.binding) == (D("8.00"), "capital")
    assert found.unit_profit == D("7.68")  # 15.48 - 0.975 x 8.00
    assert (found.first_order_cost, found.first_order_share) == (D("4000.00"), D(1))


def test_a_price_that_fees_alone_use_up_has_no_ceiling():
    # 8.00: referral 1.20, fulfilment 5.00, storage 0.10, returns 0.352, ads 0.96 leave
    # 0.388, less than the 1.44 an 18% margin needs before the product has cost anything.
    found = cost_ceiling(D("8.00"), amazon(), plan())
    assert not found.feasible
    assert found.margin_ceiling < 0
    assert (found.ceiling, found.headroom, found.first_order_cost) == (D(0), D(0), D(0))
    assert found.unit_profit == D("0.388")


def test_no_storage_table_leaves_the_storage_line_out():
    found = cost_ceiling(D("30.00"), amazon(storage=None), plan())
    assert "storage" not in [line.key for line in found.lines]
    # Ten cents more profit before the product: (15.58 - 5.40) / 0.975 = 10.44...
    assert found.ceiling == D("10.44")


def test_the_users_own_guess_is_worked_out_beside_the_ceiling_and_changes_nothing():
    plain = cost_ceiling(D("30.00"), amazon(), plan())
    cheap = cost_ceiling(D("30.00"), amazon(), plan(landed_cost_share="0.30"))
    assert cheap.ceiling == plain.ceiling and cheap.unit_profit == plain.unit_profit
    assert cheap.assumed is not None
    # 9.00 landed: 15.48 - 0.975 x 9.00 = 6.705, a margin of 22.35%.
    assert (cheap.assumed.landed, cheap.assumed.unit_profit) == (D("9.00"), D("6.705"))
    assert cheap.assumed.margin_after_ads == D("0.2235")
    assert cheap.assumed.meets_target and cheap.assumed.within_capital
    assert cheap.assumed.first_order_cost == D("4500.00")

    dear = cost_ceiling(D("30.00"), amazon(), plan(landed_cost_share="0.40", capital="5000"))
    assert dear.assumed is not None
    # 12.00 landed: 15.48 - 11.70 = 3.78, a margin of 12.6%; 500 units cost 6,000.
    assert dear.assumed.margin_after_ads == D("0.126")
    assert not dear.assumed.meets_target and not dear.assumed.within_capital


def test_the_referral_minimum_counts_when_it_is_the_larger():
    low = cost_ceiling(D("30.00"), amazon(rate="0.005"), plan())
    lines = {line.key: line.amount for line in low.lines}
    # Half a percent of 30.00 is 0.15; the 0.30 minimum applies.
    assert lines["referral"] == D("-0.30")


prices = st.decimals(min_value=D("5"), max_value=D("400"), places=2)
shares = st.decimals(min_value=D("0"), max_value=D("0.4"), places=2)


@settings(max_examples=150, deadline=None)
@given(
    price=prices,
    fulfilment=st.decimals(min_value=D("0"), max_value=D("40"), places=2),
    storage=st.decimals(min_value=D("0"), max_value=D("3"), places=2),
    rate=st.decimals(min_value=D("0.05"), max_value=D("0.25"), places=2),
    margin=st.decimals(min_value=D("0.01"), max_value=D("0.5"), places=2),
    ads=shares,
    returns=shares,
    capital=st.decimals(min_value=D("500"), max_value=D("500000"), places=2),
    units=st.integers(min_value=1, max_value=20000),
)
def test_the_ceiling_always_meets_the_target_and_a_cent_more_never_does(
    price, fulfilment, storage, rate, margin, ads, returns, capital, units
):
    fees_ = AmazonFees(referral(str(rate)), fulfilment, storage)
    chosen = Plan(capital, margin, ads, returns, units)
    found = cost_ceiling(price, fees_, chosen)

    assert found.ceiling >= 0
    assert found.ceiling == found.ceiling.quantize(CENT)
    assert found.first_order_cost == found.ceiling * units
    assert found.binding in ("margin", "capital")
    if not found.feasible:
        assert found.ceiling == 0
        return
    # At the ceiling the margin is met, and a first order fits the capital.
    assert found.margin_at_ceiling >= margin
    assert found.first_order_cost <= capital
    if found.binding == "margin":
        over = economics._run(price, found.ceiling + CENT, fees_, chosen)
        assert over.margin_after_ad < margin
    else:
        assert (found.ceiling + CENT) * units > capital
