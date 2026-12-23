"""Opportunities: what a mission's analysis stores, how it is ordered, argued against and read.

The fee tables here are the test's own, small enough to work by hand and in force on any
date, so nothing depends on which of Amazon's tables covers today.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text

from huntscout.modules.catalog.service import FigureInfo, ProductOut, SnapshotOut
from huntscout.modules.research import analysis, critique
from huntscout.modules.research import opportunities as stored

from .test_research import API, drive, mission, run_of, start

D = Decimal
TODAY = datetime.now(UTC).date()
HEADER = (
    "ASIN,Product Name,Brand,Category,Price,Rating,Reviews,BSR,Monthly Sales,"
    "Monthly Revenue,Sellers,Weight,Length,Width,Height\n"
)
MAPPING = {
    "asin": "ASIN",
    "title": "Product Name",
    "brand": "Brand",
    "category": "Category",
    "price": "Price",
    "rating": "Rating",
    "review_count": "Reviews",
    "bsr": "BSR",
    "monthly_sales": "Monthly Sales",
    "monthly_revenue": "Monthly Revenue",
    "seller_count": "Sellers",
    "weight_lb": "Weight",
    "length_in": "Length",
    "width_in": "Width",
    "height_in": "Height",
}
KITCHEN = "Kitchen & Dining"
NOW = HEADER + (
    f"B0OPP00001,Garlic Press,Alpha,{KITCHEN},24.99,4.2,180,5200,900,22491.00,2,0.8,8,3,2\n"
    f"B0OPP00002,Spatula Set,Beta,{KITCHEN},19.99,4.6,2400,1500,2500,49975.00,1,1.0,12,4,2\n"
    f"B0OPP00003,Cutting Board,Gamma,{KITCHEN},34.00,4.4,650,8000,600,20400.00,1,3.5,16,11,1\n"
    f"B0OPP00004,Mini Whisk,Delta,{KITCHEN},18.50,4.0,90,12000,300,5550.00,3,0.3,9,2,2\n"
    f"B0OPP00005,Salt Mill,Alpha,{KITCHEN},29.00,4.3,320,4000,700,20300.00,1,1.1,9,3,3\n"
    f"B0OPP00006,Tea Infuser,,{KITCHEN},21.00,,,,,,,,,,\n"
    f"B0OPP00007,Stock Pot,Epsilon,{KITCHEN},18.00,4.1,45,30000,120,2160.00,1,12,20,16,10\n"
    "B0OPP00008,Dog Leash,Zeta,Pet Supplies,22.00,4.5,800,2000,1500,33000.00,6,0.5,6,4,2\n"
)
# Two earlier readings of the garlic press from the same tool: a history to measure.
EARLIER = HEADER + f"B0OPP00001,Garlic Press,Alpha,{KITCHEN},26.99,4.2,150,5600,800,,2,,,,\n"
EARLIEST = HEADER + f"B0OPP00001,Garlic Press,Alpha,{KITCHEN},25.99,4.1,120,6000,700,,2,,,,\n"

FULFILMENT = {
    "dimensional_divisor": "139",
    "size_tiers": [
        {
            "key": "standard",
            "label": "Standard",
            "max_weight_lb": "20",
            "max_longest_in": "18",
            "max_median_in": "14",
            "max_shortest_in": "8",
        },
        {"key": "bulky", "label": "Bulky", "max_weight_lb": "50", "storage_class": "oversize"},
    ],
    "rates": [
        {"size_tier": "standard", "weight_max_lb": "1", "fee": "4.00"},
        {"size_tier": "standard", "weight_max_lb": "20", "fee": "6.00"},
        {"size_tier": "bulky", "fee": "16.00"},
    ],
}
REFERRAL = {
    "categories": [
        {
            "key": key,
            "label": label,
            "tiers": [{"up_to": None, "rate": "0.15"}],
            "minimum": "0.30",
        }
        for key, label in (("home_kitchen", "Home and Kitchen"), ("everything_else", "Everything"))
    ]
}
# 1.728 a cubic foot is a tenth of a cent a cubic inch.
STORAGE = {
    "rates": [
        {"storage_class": name, "months": list(range(1, 13)), "per_cubic_foot": "1.728"}
        for name in ("standard", "oversize")
    ]
}
TABLES = (
    ("fba_fulfilment", "Test fulfilment fees", FULFILMENT),
    ("referral", "Test referral fees", REFERRAL),
    ("storage", "Test storage fees", STORAGE),
)
EVERY_KIND = tuple(kind for kind, _, _ in TABLES)
COUNTS = {"ranked": 5, "insufficient_evidence": 1, "excluded": 1, "blocked": 0}


def load(client, account, org, content, days_ago=0, label="Tool export"):
    response = client.post(
        f"{API}/imports",
        json={
            "filename": "products.csv",
            "content": content,
            "mapping": MAPPING,
            "source_label": label,
            "observed_on": (TODAY - timedelta(days=days_ago)).isoformat(),
        },
        headers=account.headers(org),
    )
    assert response.status_code == 201, response.text
    return response.json()


def add_tables(client, owner, org, kinds=EVERY_KIND, verify=()):
    """Gives the workspace the test's fee tables. Returns their ids by kind."""
    ids = {}
    for kind, name, data in TABLES:
        if kind not in kinds:
            continue
        response = client.post(
            f"{API}/reference-tables",
            json={
                "kind": kind,
                "name": name,
                "version": "test",
                "effective_from": "2020-01-01",
                "source_url": "https://example.com/fees",
                "data": data,
            },
            headers=owner.headers(org),
        )
        assert response.status_code == 201, response.text
        ids[kind] = response.json()["id"]
        if kind in verify:
            confirm(client, owner, org, ids[kind])
    return ids


def confirm(client, owner, org, table_id):
    done = client.post(f"{API}/reference-tables/{table_id}/verify", headers=owner.headers(org))
    assert done.status_code == 200, done.text


@pytest.fixture
def team(client, register):
    owner, researcher, viewer = (
        register(f"{name}@example.com") for name in ("olive", "rita", "vera")
    )
    org = owner.create_org("Research")
    researcher.join(owner, org, "researcher")
    viewer.join(owner, org, "viewer")
    return client, org, owner, researcher, viewer


@pytest.fixture
def market(team):
    """A catalog with full figures, a short history and fee tables in force."""
    client, org, owner, researcher, _ = team
    add_tables(client, owner, org)
    load(client, researcher, org, EARLIEST, days_ago=100)
    load(client, researcher, org, EARLIER, days_ago=45)
    load(client, researcher, org, NOW)
    return team


def opportunities(client, account, org, run_id):
    response = client.get(f"{API}/runs/{run_id}/opportunities", headers=account.headers(org))
    assert response.status_code == 200, response.text
    return response.json()


def opportunity(client, account, org, opportunity_id):
    response = client.get(f"{API}/opportunities/{opportunity_id}", headers=account.headers(org))
    assert response.status_code == 200, response.text
    return response.json()


def finished(client, account, org, body=None):
    _, run_id = start(client, account, org, body or mission())
    drive()
    run = run_of(client, account, org, run_id)
    assert run["status"] == "completed", run["status_reason"]
    return run


def by_asin(found):
    return {item["asin"]: item for item in found["items"]}


def detail_of(client, account, org, run, asin):
    found = opportunities(client, account, org, run["id"])
    return opportunity(client, account, org, by_asin(found)[asin]["id"])


def metric(one, key):
    for dimension in one["detail"]["dimensions"]:
        for found in dimension["metrics"]:
            if found["key"] == key:
                return found
    return None


def doubts(one):
    return {doubt["key"]: doubt for doubt in one["detail"]["critique"]["doubts"]}


def levers(one):
    return " ".join(lever["text"] for lever in one["detail"]["levers"])


# --- what a run stores ------------------------------------------------------------------------


def test_a_mission_ranks_what_has_evidence_and_says_why_the_rest_is_not(market):
    client, org, _, researcher, viewer = market
    estimate = client.post(
        f"{API}/missions/estimate", json=mission(), headers=researcher.headers(org)
    ).json()
    assert estimate["ranking"] == {
        "counts": COUNTS,
        "blocked_by": [],
        "defaults": ["ads_share", "first_order_units", "return_rate"],
        "profile": "v1-uncalibrated",
        "calibrated": False,
        # Kitchen tools: nothing of a regulated kind that a mission must allow.
        "blocked_kinds": [],
    }
    assert estimate["stages"][2] == {
        "title": "Score",
        "detail": "5 of 7 products that fit have enough evidence to be ranked today.",
    }

    run = finished(client, researcher, org)
    assert run["result"]["summary"] == "7 products fit your constraints. 5 of them are ranked."
    assert run["result"]["ranking"]["counts"] == COUNTS
    assert run["result"]["ranking"]["kept"] == 7
    assert run["steps"][2]["output"]["summary"] == "5 of 7 products ranked."
    challenged = run["steps"][3]["output"]
    assert challenged["data"]["challenged"] == 7 and challenged["data"]["dropped"] == 0
    assert challenged["summary"] == (
        f"{challenged['data']['doubts']} doubts recorded. 0 of 5 ranked results marked as "
        "resting on thin evidence."
    )

    found = opportunities(client, viewer, org, run["id"])
    assert found["profile"] == {"version": "v1-uncalibrated", "calibrated": False}
    assert found["counts"] == COUNTS
    items = found["items"]
    # The pet product is outside the mission's categories, so it was never scored.
    assert sorted(i["asin"] for i in items) == [f"B0OPP0000{n}" for n in range(1, 8)]
    # Ranked results first, best first; then the ones that need evidence; then the excluded.
    assert [i["status"] for i in items] == ["ranked"] * 5 + ["insufficient_evidence", "excluded"]
    assert [i["rank"] for i in items] == [1, 2, 3, 4, 5, None, None]
    for item in items[:5]:
        assert D(item["score_low"]) <= D(item["score"]) <= D(item["score_high"])
        # The range is as wide as the share of the score that rests on nothing.
        assert D(item["score_high"]) - D(item["score_low"]) == 100 * (1 - D(item["known_weight"]))
        assert item["band"] in ("high", "medium", "low") and item["confidence"] is not None
        assert item["verdict"] == "holds" and item["reason"] is None
        assert item["ceiling"] is not None and item["doubts"] > 0
        # A result that holds up has nothing serious against it and fewer than three cautions.
        by = item["doubts_by"]
        assert sorted(by) == ["caution", "note", "serious"]
        assert sum(by.values()) == item["doubts"]
        assert by["serious"] == 0 and by["caution"] < 3

    # The garlic press alone has a history, so more of its score is known: demand, profit,
    # competition, rating, stability, compliance and capital carry 0.90 of the weight;
    # without a history, stability's 0.08 is missing. Sourcing's 0.10 is unknown for all.
    first = items[0]
    assert (first["asin"], first["title"], first["brand"]) == (
        "B0OPP00001",
        "Garlic Press",
        "Alpha",
    )
    assert first["known_weight"] == "0.90"
    assert {i["known_weight"] for i in items[1:5]} == {"0.82"}
    assert (first["price"], first["monthly_units"], first["review_count"]) == ("24.99", "900", 180)

    infuser, pot = items[5], items[6]
    assert infuser["asin"] == "B0OPP00006"
    assert (infuser["rank"], infuser["verdict"], infuser["ceiling"]) == (None, None, None)
    assert infuser["reason"] == (
        "Not enough is known about demand and profitability. The package size and weight are "
        "not known, so the fulfilment fee cannot be looked up."
    )
    # 18.00 with a 16.00 fulfilment fee: nothing is left before the product has cost a cent.
    assert pot["asin"] == "B0OPP00007"
    assert pot["reason"] == (
        "At $18.00, Amazon's fees, advertising and returns leave no room for the product at a "
        "margin of 18%."
    )
    assert pot["ceiling"] is None and pot["verdict"] is None

    one = opportunity(client, viewer, org, first["id"])
    assert (one["mission_name"], one["run_attempt"]) == ("Kitchen under 15k", 1)
    assert one["run_id"] == run["id"]
    # The headline is the sum of what each dimension adds, known or not.
    added = sum(D(d["contribution"]) for d in one["detail"]["dimensions"])
    assert abs(added - D(one["score"])) <= D("0.4")
    unknown = [d["key"] for d in one["detail"]["dimensions"] if d["points"] is None]
    assert unknown == ["sourcing"]
    # A garlic press touches food: one rule, 60 points on a curve that never gives 100.
    rules = metric(one, "compliance_burden")
    assert (rules["value"], rules["shown"], rules["points"]) == ("1", "1 rule", "60.0")
    assert (rules["data_class"], rules["age_days"]) == ("platform_estimate", None)
    assert rules["evidence"] == ["rule.set", "rule.food_contact"]

    assert client.get(f"{API}/runs/{run['id']}/opportunities").status_code == 401
    assert client.get(f"{API}/opportunities/{first['id']}").status_code == 401


def test_the_cost_ceiling_follows_from_the_fee_tables_and_the_plan(market):
    """At 24.99, 8 x 3 x 2 in and 0.8 lb, with the test's tables and the default plan:

    referral 24.99 x 0.15 = 3.7485; fulfilment 4.00; storage 48 cu in x 0.001 = 0.048;
    referral given back on a refund 3.7485 - 0.7497 = 2.9988;
    returns 0.05 x (24.99 - 2.9988 - 0.5 L) = 1.09956 - 0.025 L; advertising 2.9988;
    profit after ads = 13.09514 - 0.975 L; an 18% margin needs 4.4982;
    highest cost = 8.59694 / 0.975 = 8.817..., so 8.81; profit there 4.50539.
    """
    client, org, _, researcher, viewer = market
    run = finished(client, researcher, org)
    one = detail_of(client, viewer, org, run, "B0OPP00001")
    economics = one["detail"]["economics"]
    assert economics["feasible"] is True
    assert (economics["margin_ceiling"], economics["capital_ceiling"]) == ("8.81", "30.00")
    assert (economics["ceiling"], economics["binding"]) == ("8.81", "margin")
    assert (economics["unit_profit"], economics["headroom"]) == ("4.51", "0.3525")
    assert (economics["first_order_units"], economics["first_order_cost"]) == (500, "4405.00")
    assert economics["first_order_share"] == "0.2937"
    assert [(line["key"], line["amount"]) for line in economics["lines"]] == [
        ("price", "24.99"),
        ("referral", "-3.75"),
        ("fulfilment", "-4.00"),
        ("storage", "-0.05"),
        ("returns", "-0.88"),
        ("ads", "-3.00"),
        ("landed", "-8.81"),
        ("profit", "4.51"),
    ]
    assert economics["fee_category"] == {
        "key": "home_kitchen",
        "label": "Home and Kitchen",
        "how": "alias",
        "matched": "Kitchen & Dining",
    }
    assert (economics["size_tier"], economics["oversize"]) == ("Standard", False)
    assert economics["storage_included"] is True and economics["assumed"] is None
    assert one["ceiling"] == "8.81"
    assert one["detail"]["plan"] == {
        "capital": "15000.00",
        "target_margin": "0.1800",
        "ads_share": "0.1200",
        "return_rate": "0.0500",
        "first_order_units": 500,
        "landed_cost_share": None,
        "defaults": ["ads_share", "first_order_units", "return_rate"],
    }
    assert doubts(one)["defaults"]["severity"] == "note"

    # The user's own plan: 10% advertising, 3% returns, 1,000 units from 5,000 of capital.
    # Returns 0.659736 - 0.015 L and advertising 2.499 give 14.034764 - 0.985 L; the margin
    # alone would allow 9.68, but 5,000 for 1,000 units is 5.00 a unit.
    own = mission(
        name="Own plan",
        constraints={
            "capital_usd": "5000",
            "ads_share": "0.10",
            "return_rate": "0.03",
            "first_order_units": 1000,
            "landed_cost_share": "0.30",
            "risk_tolerance": "low",
        },
    )
    second = finished(client, researcher, org, own)
    one = detail_of(client, viewer, org, second, "B0OPP00001")
    economics = one["detail"]["economics"]
    assert (economics["margin_ceiling"], economics["capital_ceiling"]) == ("9.68", "5.00")
    assert (economics["ceiling"], economics["binding"]) == ("5.00", "capital")
    assert economics["unit_profit"] == "9.11"  # 14.034764 - 0.985 x 5.00
    assert (economics["first_order_cost"], economics["first_order_share"]) == (
        "5000.00",
        "1.0000",
    )
    # The guess of 30% of the price is 7.50: 14.034764 - 7.3875 = 6.647264, or 26.60%.
    assumed = economics["assumed"]
    assert (assumed["landed"], assumed["unit_profit"]) == ("7.50", "6.65")
    assert (assumed["margin_after_ads"], assumed["meets_target"]) == ("0.2660", True)
    assert (assumed["first_order_cost"], assumed["within_capital"]) == ("7500.00", False)
    assert one["detail"]["plan"]["defaults"] == []
    assert one["detail"]["risk_tolerance"] == "low"
    assert "defaults" not in doubts(one)
    assert doubts(one)["capital_bound"]["severity"] == "caution"
    found = {finding["key"]: finding for finding in one["detail"]["findings"]}
    assert found["capital_limit"]["text"] == (
        "Your capital sets that limit, not the margin: 1,000 units for $5,000.00 is $5.00 a "
        "unit. The margin alone would allow $9.68."
    )
    assert found["assumed"]["text"].startswith(
        "At your guess of 30% of the price ($7.50 landed), the margin after ads is 27%, "
        "which meets your 18%."
    )
    assert "Defaults were used" not in " ".join(second["result"]["notes"])


def test_everything_said_cites_evidence_that_exists(market):
    client, org, _, researcher, viewer = market
    run = finished(client, researcher, org)
    found = opportunities(client, viewer, org, run["id"])
    classes = {
        "observed",
        "user_supplied",
        "provider_estimate",
        "platform_estimate",
        "assumption",
        "ai_inference",
        "derived",
        "plan",
    }
    cited = 0
    for item in found["items"]:
        one = opportunity(client, viewer, org, item["id"])
        evidence = one["evidence"]
        keys = [fact["key"] for fact in evidence]
        assert len(keys) == len(set(keys))
        known = set(keys)
        for fact in evidence:
            assert fact["data_class"] in classes and fact["source"]
            assert set(fact["inputs"]) <= known, (item["asin"], fact["key"])
            if fact["kind"] == "reading" and fact["key"] != "package":
                assert fact["observed_on"] is not None
            if fact["kind"] == "calculation":
                assert fact["method"]
        detail = one["detail"]
        for finding in detail["findings"]:
            assert finding["evidence"] and set(finding["evidence"]) <= known
            cited += len(finding["evidence"])
        for dimension in detail["dimensions"]:
            for found_metric in dimension["metrics"]:
                assert found_metric["evidence"] and set(found_metric["evidence"]) <= known
        for doubt in detail["critique"]["doubts"]:
            assert set(doubt["evidence"]) <= known
        # The list counts the same doubts the result itself shows, by how much they matter.
        severities = [doubt["severity"] for doubt in detail["critique"]["doubts"]]
        assert item["doubts_by"] == {
            name: severities.count(name) for name in ("serious", "caution", "note")
        }
        assert detail["critique"]["findings_dropped"] == 0
        listed = client.get(
            f"{API}/opportunities/{item['id']}/evidence", headers=viewer.headers(org)
        )
        assert listed.status_code == 200 and listed.json() == evidence
    assert cited == run["steps"][3]["output"]["data"]["cited"]

    one = detail_of(client, viewer, org, run, "B0OPP00001")
    facts = {fact["key"]: fact for fact in one["evidence"]}
    assert list(facts)[:5] == [
        "plan.capital",
        "plan.target_margin",
        "plan.ads_share",
        "plan.return_rate",
        "plan.first_order_units",
    ]
    assert (facts["plan.capital"]["data_class"], facts["plan.capital"]["source"]) == (
        "plan",
        "Set in the mission",
    )
    assert facts["plan.ads_share"]["data_class"] == "assumption"
    assert facts["price"] == {
        "key": "price",
        "label": "Price",
        "value": "$24.99",
        "kind": "reading",
        "data_class": "user_supplied",
        "source": "Tool export",
        "observed_on": TODAY.isoformat(),
        "method": "",
        "inputs": [],
    }
    assert facts["monthly_sales"]["data_class"] == "provider_estimate"
    assert facts["fee.fulfilment"]["value"] == "$4.00 (Standard)"
    assert facts["fee.fulfilment"]["source"] == (
        "Reference table: Test fulfilment fees, version test (draft, not confirmed)"
    )
    assert facts["calc.cost_ceiling"]["value"] == "$8.81"
    assert facts["calc.cost_ceiling"]["data_class"] == "derived"
    assert facts["calc.cost_ceiling"]["inputs"] == [
        "price",
        "package",
        "fee.referral",
        "fee.fulfilment",
        "fee.storage",
        "plan.target_margin",
        "plan.ads_share",
        "plan.return_rate",
        "plan.first_order_units",
        "plan.capital",
    ]


def test_history_gives_a_trend_and_steadiness_and_other_tools_are_not_compared(market):
    client, org, _, researcher, viewer = market
    # Another tool's figures: close to the first tool's for the cutting board today, and an
    # old, much lower estimate for the salt mill.
    other = HEADER + f"B0OPP00003,Cutting Board,Gamma,{KITCHEN},,,,,620,,,,,,\n"
    load(client, researcher, org, other, label="Other tool")
    older = HEADER + f"B0OPP00005,Salt Mill,Alpha,{KITCHEN},,,,,400,,,,,,\n"
    load(client, researcher, org, older, days_ago=60, label="Other tool")
    run = finished(client, researcher, org)

    press = detail_of(client, viewer, org, run, "B0OPP00001")
    # 700 a month 100 days ago and 900 today, by the same tool: +28.6%, or +25.7% in 90 days.
    # The reading 45 days ago is passed over for the one nearest to 90 days.
    trend = metric(press, "demand_trend")
    assert (trend["value"], trend["shown"]) == ("0.257143", "+26% over 90 days")
    assert trend["data_class"] == "provider_estimate"
    facts = {fact["key"]: fact for fact in press["evidence"]}
    assert facts["calc.demand_trend"]["value"] == "+29% in 100 days"
    assert facts["calc.demand_trend"]["method"] == (
        f"Tool export estimated 700 units a month on {TODAY - timedelta(days=100)} and 900 on "
        f"{TODAY}. Scored as the change over 90 days."
    )
    # Prices 25.99, 26.99, 24.99: mean 25.99, spread sqrt(2/3) = 0.8165, or 3.1% of the mean.
    # Ranks 6000, 5600, 5200: mean 5600, spread 326.6, or 5.8%.
    assert metric(press, "price_volatility")["shown"] == "3.1% around its average"
    assert metric(press, "rank_volatility")["shown"] == "5.8% around its average"
    texts = {finding["key"]: finding["text"] for finding in press["detail"]["findings"]}
    assert texts["trend"] == f"Estimated sales rose 29% in the 100 days to {TODAY}."
    assert texts["steadiness"] == (
        "Over 3 readings in 100 days the price moved 3.1% around its average, and the sales "
        "rank 5.8%."
    )

    # One reading: no trend and no steadiness, and the result says what would give them.
    whisk = detail_of(client, viewer, org, run, "B0OPP00004")
    assert metric(whisk, "demand_trend") is None and metric(whisk, "price_volatility") is None
    missing = {d["key"]: d["missing"] for d in whisk["detail"]["dimensions"]}
    assert missing["demand"] == ["demand_trend"]
    assert missing["stability"] == ["price_volatility", "rank_volatility"]
    named = {d["key"]: d["missing_labels"] for d in whisk["detail"]["dimensions"]}
    assert named["stability"] == ["How much the price moves", "How much the sales rank moves"]
    assert named["sourcing"] == ["Best quote against the highest landed cost"]
    assert "two dates at least four weeks apart" in levers(whisk)
    assert "3 readings over at least 30 days" in levers(whisk)

    # Two tools within 15% of each other on the same day count as two sources.
    board = detail_of(client, viewer, org, run, "B0OPP00003")
    units = metric(board, "monthly_units")
    assert units["sources"] == 2
    assert D(units["confidence"]) > D(metric(whisk, "monthly_units")["confidence"])
    assert "monthly_sales" not in doubts(board)["one_source"]["evidence"]
    assert metric(board, "demand_trend") is None

    # A different tool's old estimate is never read as a trend.
    mill = detail_of(client, viewer, org, run, "B0OPP00005")
    assert metric(mill, "demand_trend") is None
    assert metric(mill, "monthly_units")["sources"] == 1


def test_the_largest_brands_share_comes_from_the_catalog_and_says_so(market):
    client, org, _, researcher, viewer = market
    run = finished(client, researcher, org)
    one = detail_of(client, viewer, org, run, "B0OPP00004")
    # Six kitchen products have a brand and a revenue estimate, 120,876 a month between
    # them; Beta's 49,975 is 41.3%.
    assert one["detail"]["market"] == {
        "category": "Kitchen & Dining",
        "products": 7,
        "with_revenue": 6,
        "top_brand": "Beta",
        "top_brand_share": "0.4134",
        "median_reviews": 250,
        "median_price": "21.00",
    }
    share = metric(one, "top_brand_share")
    assert (share["value"], share["shown"]) == ("0.41344", "41% held by Beta")
    fact = next(f for f in one["evidence"] if f["key"] == "calc.top_brand_share")
    assert fact["source"] == "Calculated from your catalog"
    assert fact["method"].endswith("It describes your catalog, not the whole of Amazon.")


def test_confirmed_fee_tables_raise_the_confidence_and_earlier_results_stay_as_they_were(team):
    client, org, owner, researcher, viewer = team
    ids = add_tables(client, owner, org)
    load(client, researcher, org, NOW)
    first = finished(client, researcher, org)
    before = detail_of(client, viewer, org, first, "B0OPP00001")
    assert before["detail"]["economics"]["draft_fees"] == [
        "fee.referral",
        "fee.fulfilment",
        "fee.storage",
    ]
    assert metric(before, "cost_headroom")["data_class"] == "assumption"
    assert doubts(before)["draft_fees"]["severity"] == "caution"
    assert "The fee tables are drafts" in levers(before)

    for table in ids.values():
        confirm(client, owner, org, table)
    second = finished(client, researcher, org, mission(name="After confirming"))
    after = detail_of(client, viewer, org, second, "B0OPP00001")
    assert after["detail"]["economics"]["draft_fees"] == []
    # The price and the package are the user's own figures: the weakest link now.
    assert metric(after, "cost_headroom")["data_class"] == "user_supplied"
    assert "draft_fees" not in doubts(after)
    assert "The fee tables are drafts" not in levers(after)
    assert D(after["confidence"]) > D(before["confidence"])
    # Same figures, same score: only how far it can be trusted changed.
    assert after["score"] == before["score"]
    assert after["detail"]["economics"]["ceiling"] == before["detail"]["economics"]["ceiling"]

    # What the first run stored is a record of that run.
    assert detail_of(client, viewer, org, first, "B0OPP00001") == before


def test_a_category_the_fee_table_does_not_name_takes_the_catch_all_row_and_says_so(team):
    client, org, owner, researcher, viewer = team
    add_tables(client, owner, org, verify=EVERY_KIND)
    widget = "B0OPP00009,Widget,Eta,Widgets,25.00,4.0,100,9000,400,10000.00,1,0.8,8,3,2\n"
    load(client, researcher, org, NOW + widget)
    run = finished(client, researcher, org, mission(constraints={"categories_include": []}))
    one = detail_of(client, viewer, org, run, "B0OPP00009")
    assert one["status"] == "ranked"
    assert one["detail"]["economics"]["fee_category"] == {
        "key": "everything_else",
        "label": "Everything",
        "how": "fallback",
        "matched": "Widgets",
    }
    fact = next(f for f in one["evidence"] if f["key"] == "fee.referral")
    # The table is confirmed; the choice of row is the assumption.
    assert fact["data_class"] == "assumption"
    assert fact["method"] == (
        "The catalog's category \"Widgets\" is not one the fee table names, so the table's "
        "catch-all row is used. The real fee may differ."
    )
    assert doubts(one)["fee_category"]["severity"] == "caution"
    assert one["detail"]["economics"]["draft_fees"] == []
    assert "The fee tables are drafts" not in levers(one)
    assert metric(one, "cost_headroom")["data_class"] == "assumption"

    # A department the table has no row for (pet products) falls back the same way.
    leash = detail_of(client, viewer, org, run, "B0OPP00008")
    assert leash["detail"]["economics"]["fee_category"]["how"] == "fallback"
    # Six sellers on one listing is named as a doubt.
    assert doubts(leash)["many_sellers"]["evidence"] == ["seller_count"]


def test_without_fee_tables_nothing_is_ranked_and_the_run_says_what_to_do(team):
    client, org, owner, researcher, viewer = team
    load(client, researcher, org, NOW)
    estimate = client.post(
        f"{API}/missions/estimate", json=mission(), headers=researcher.headers(org)
    ).json()
    assert estimate["ranking"]["counts"]["ranked"] == 0
    assert estimate["ranking"]["blocked_by"] == [
        "No fulfilment fee or referral fee table is in force. Import the fee tables under "
        "Reference data."
    ]
    run = finished(client, researcher, org)
    assert run["result"]["summary"] == (
        "7 products fit your constraints. None could be ranked: each one says what is missing."
    )
    one = detail_of(client, viewer, org, run, "B0OPP00001")
    assert (one["status"], one["rank"], one["verdict"]) == ("insufficient_evidence", None, None)
    assert one["reason"] == (
        "Not enough is known about profitability. No fulfilment fee or referral fee table is "
        "in force."
    )
    assert one["detail"]["economics"] is None

    # With fulfilment and referral tables but no storage table, results are ranked and the
    # sums leave storage out: (13.14314 - 4.4982) / 0.975 = 8.866..., so 8.86.
    add_tables(client, owner, org, kinds=("fba_fulfilment", "referral"))
    run = finished(client, researcher, org, mission(name="No storage table"))
    one = detail_of(client, viewer, org, run, "B0OPP00001")
    assert one["status"] == "ranked"
    economics = one["detail"]["economics"]
    assert (economics["ceiling"], economics["storage_included"]) == ("8.86", False)
    assert "storage" not in [line["key"] for line in economics["lines"]]
    assert doubts(one)["left_out"]["text"].endswith(
        "Storage is not counted either: no storage table is in force."
    )


def test_a_mission_that_ships_itself_is_listed_but_not_ranked(market):
    client, org, _, researcher, viewer = market
    run = finished(client, researcher, org, mission(constraints={"fulfilment": "FBM"}))
    found = opportunities(client, viewer, org, run["id"])
    assert found["counts"] == {
        "ranked": 0,
        "insufficient_evidence": 7,
        "excluded": 0,
        "blocked": 0,
    }
    press = by_asin(found)["B0OPP00001"]
    assert press["reason"] == (
        "Not enough is known about profitability. The mission sells with its own shipping, "
        "and its pick, pack and postage costs are not known here."
    )
    assert any("Fulfilment by Amazon only" in note for note in run["result"]["notes"])


def test_only_the_best_results_are_kept_and_the_run_says_so(market, monkeypatch):
    client, org, _, researcher, viewer = market
    monkeypatch.setattr(stored, "KEEP_RANKED", 2)
    monkeypatch.setattr(stored, "KEEP_OTHER", 1)
    run = finished(client, researcher, org)
    ranking = run["result"]["ranking"]
    assert (ranking["counts"]["ranked"], ranking["kept"]) == (5, 3)
    assert "Only the best 2 ranked results and 1 of the others are kept." in run["result"]["notes"]
    found = opportunities(client, viewer, org, run["id"])
    assert [(i["rank"], i["status"]) for i in found["items"]] == [
        (1, "ranked"),
        (2, "ranked"),
        (None, "insufficient_evidence"),
    ]


def test_opportunities_belong_to_their_run_and_their_workspace(market, register, admin_engine):
    client, org, _, researcher, viewer = market
    created, run_id = start(client, researcher, org)
    # Nothing is stored before the run has scored anything.
    assert opportunities(client, viewer, org, run_id)["items"] == []
    drive()
    found = opportunities(client, viewer, org, run_id)
    first = found["items"][0]["id"]

    mallory = register("mallory@example.com")
    elsewhere = mallory.create_org("Elsewhere")
    for path in (
        f"runs/{run_id}/opportunities",
        f"opportunities/{first}",
        f"opportunities/{first}/evidence",
    ):
        # Not from another workspace, and not by naming this one without belonging to it.
        assert client.get(f"{API}/{path}", headers=mallory.headers(elsewhere)).status_code == 404
        assert client.get(f"{API}/{path}", headers=mallory.headers(org)).status_code == 404
    missing = "00000000-0000-0000-0000-000000000000"
    for path in (
        f"runs/{missing}/opportunities",
        f"opportunities/{missing}",
        f"opportunities/{missing}/evidence",
    ):
        assert client.get(f"{API}/{path}", headers=viewer.headers(org)).status_code == 404

    # A second mission stores its own results; the first keeps its own.
    second = finished(client, researcher, org, mission(name="Again"))
    again = opportunities(client, viewer, org, second["id"])
    assert {i["id"] for i in again["items"]}.isdisjoint({i["id"] for i in found["items"]})
    assert [i["asin"] for i in again["items"]] == [i["asin"] for i in found["items"]]

    # Deleting a mission takes its results and their evidence with it.
    with admin_engine.connect() as conn:
        assert conn.execute(text("select count(*) from opportunities")).scalar_one() == 14
    gone = client.delete(f"{API}/missions/{created['id']}", headers=researcher.headers(org))
    assert gone.status_code == 204
    again_first = client.get(f"{API}/opportunities/{first}", headers=viewer.headers(org))
    assert again_first.status_code == 404
    with admin_engine.connect() as conn:
        assert conn.execute(text("select count(*) from opportunities")).scalar_one() == 7
        runs = conn.execute(text("select distinct run_id::text from evidence")).scalars().all()
        assert runs == [second["id"]]


# --- the analysis, piece by piece (pure) ------------------------------------------------------

KNOWN = [("home_kitchen", "Home and Kitchen"), ("everything_else", "Everything Else")]


@pytest.mark.parametrize(
    "category,expected",
    [
        ("Home & Kitchen", ("home_kitchen", "label", "Home & Kitchen")),
        ("home and kitchen", ("home_kitchen", "label", "home and kitchen")),
        ("Home & Kitchen > Kitchen & Dining", ("home_kitchen", "label", "Home & Kitchen")),
        ("Kitchen & Dining", ("home_kitchen", "alias", "Kitchen & Dining")),
        ("Gadgets > Kitchen & Dining", ("home_kitchen", "alias", "Kitchen & Dining")),
        # A department whose row this table does not have.
        ("Pet Supplies", ("everything_else", "fallback", "Pet Supplies")),
        ("Widgets", ("everything_else", "fallback", "Widgets")),
        ("", ("everything_else", "fallback", "")),
    ],
)
def test_a_catalog_category_is_matched_to_a_row_of_the_referral_table(category, expected):
    found = analysis.fee_category(category, KNOWN)
    assert found is not None
    assert (found.key, found.how, found.matched) == expected


def test_a_table_without_a_catch_all_row_leaves_an_unknown_category_unmatched():
    assert analysis.fee_category("Widgets", KNOWN[:1]) is None
    assert analysis.fee_category("Clothing", KNOWN) == analysis.FeeCategory(
        "everything_else", "Everything Else", "fallback", "Clothing"
    )


FIGURES = (
    "price",
    "rating",
    "review_count",
    "bsr",
    "monthly_sales",
    "monthly_revenue",
    "seller_count",
)


def product(asin, **figures):
    on = figures.pop("on", TODAY)
    values = {
        "marketplace": "US",
        "title": asin,
        "brand": "",
        "category": "Kitchen",
        "note": "",
        "weight_lb": None,
        "length_in": None,
        "width_in": None,
        "height_in": None,
        "revenue_per_review": None,
        "observed_on": on,
        "watchlists": [],
        "updated_at": datetime.now(UTC),
    }
    values |= dict.fromkeys(FIGURES) | figures
    info = {
        name: FigureInfo(on=on, source="csv_import", label="Tool", data_class="provider_estimate")
        for name in ("monthly_sales", "monthly_revenue")
        if values[name] is not None
    }
    return ProductOut(asin=asin, figures=info, **values)


def reading(days_ago, source="csv_import", label="Tool", **figures):
    return SnapshotOut(
        id=days_ago,
        observed_on=TODAY - timedelta(days=days_ago),
        source=source,
        source_label=label,
        **(dict.fromkeys(FIGURES) | figures),
    )


def test_the_largest_brand_is_measured_only_with_enough_products_to_measure_it():
    earning = [
        product("A", brand="Alpha", monthly_revenue=D("600"), price=D("10"), review_count=10),
        product("B", brand="alpha", monthly_revenue=D("400"), price=D("20"), review_count=30),
        product("C", brand="Beta", monthly_revenue=D("500"), price=D("30"), review_count=50),
        product("D", brand="Gamma", monthly_revenue=D("300"), price=D("40"), review_count=70),
        product("E", brand="", monthly_revenue=D("900"), price=D("50")),
        product("F", brand="Delta", price=D("60")),
    ]
    four = analysis.peers_by_category(earning, TODAY)["kitchen"]
    # Four products have both a brand and a revenue estimate: too few to name a leader.
    assert (four.count, four.with_revenue) == (6, 4)
    assert (four.top_brand, four.top_brand_share) == (None, None)
    assert (four.median_price, four.median_reviews) == (D("35"), 40)

    old = TODAY - timedelta(days=20)
    fifth = product("G", brand="Beta", monthly_revenue=D("200"), on=old)
    five = analysis.peers_by_category([*earning, fifth], TODAY)["kitchen"]
    # Alpha, in either spelling: 1,000 of 2,000.
    assert (five.top_brand_share, five.with_revenue) == (D("0.5"), 5)
    assert five.top_brand is not None and five.top_brand.casefold() == "alpha"
    assert five.median_age_days == 0

    one_brand = [product(str(n), brand="Solo", monthly_revenue=D("100")) for n in range(6)]
    alone = analysis.peers_by_category(one_brand, TODAY)["kitchen"]
    assert alone.top_brand_share is None
    assert analysis.peers_by_category([product("X", category="  ")], TODAY) == {}


def test_a_trend_compares_one_tools_estimates_and_takes_the_reading_nearest_ninety_days():
    history = [
        reading(170, monthly_sales=400),
        reading(95, monthly_sales=500),
        reading(40, monthly_sales=800),
        reading(0, monthly_sales=600),
    ]
    found = analysis._trend(history)
    assert found is not None
    # 500 to 600 in 95 days: +20%, or 18.9% over 90 days.
    assert (found.base.monthly_sales, found.days, found.change) == (500, 95, D("0.2"))
    assert found.per_90_days == D("0.2") * 90 / 95

    assert analysis._trend(history[-1:]) is None
    # Less than four weeks apart says nothing yet.
    assert analysis._trend([reading(27, monthly_sales=500), reading(0, monthly_sales=600)]) is None
    assert analysis._trend([reading(28, monthly_sales=500), reading(0, monthly_sales=600)])
    # Another tool, or another file label of the same kind of source, is not comparable.
    other = [reading(90, label="Other", monthly_sales=500), reading(0, monthly_sales=600)]
    assert analysis._trend(other) is None
    # Nothing can be said about growth from zero.
    assert analysis._trend([reading(90, monthly_sales=0), reading(0, monthly_sales=600)]) is None


def test_steadiness_needs_three_readings_over_a_month():
    prices = [reading(60, price=D("10")), reading(30, price=D("12")), reading(0, price=D("14"))]
    found = analysis._swing(prices, "price")
    assert found is not None
    # Mean 12; spread sqrt((4 + 0 + 4) / 3) = 1.63299; 13.6% of the mean.
    assert found.value.quantize(D("0.00001")) == D("0.13608")
    assert (found.readings, found.days, found.observed) == (3, 60, False)
    assert analysis._swing(prices[1:], "price") is None
    close = [reading(29, price=D("10")), reading(15, price=D("12")), reading(0, price=D("14"))]
    assert analysis._swing(close, "price") is None
    assert analysis._swing(prices, "bsr") is None
    amazon = [reading(d, source="amazon_sp_api", label="", bsr=100 + d) for d in (60, 30, 0)]
    measured = analysis._swing(amazon, "bsr")
    assert measured is not None and measured.observed is True


def test_sources_agree_when_they_are_close_in_value_and_in_time():
    two = [reading(0, monthly_sales=600), reading(10, label="Other", monthly_sales=680)]
    assert analysis._sources(two, "monthly_sales", D(600), TODAY) == 2
    far = [reading(0, monthly_sales=600), reading(10, label="Other", monthly_sales=700)]
    assert analysis._sources(far, "monthly_sales", D(600), TODAY) == 1
    stale = [reading(0, monthly_sales=600), reading(31, label="Other", monthly_sales=600)]
    assert analysis._sources(stale, "monthly_sales", D(600), TODAY) == 1
    same = [reading(0, monthly_sales=600), reading(10, monthly_sales=610)]
    assert analysis._sources(same, "monthly_sales", D(600), TODAY) == 1
    assert analysis._sources([], "monthly_sales", D(600), TODAY) == 1


# --- the case against (pure) ------------------------------------------------------------------


def stored_detail(**changes):
    """A result with nothing wrong with it: every doubt below is one change away."""
    detail = {
        "figures": {
            "price": "25.00",
            "rating": "4.2",
            "review_count": 180,
            "bsr": 5000,
            "monthly_sales": 900,
            "monthly_revenue": "22500.00",
            "seller_count": 2,
        },
        "dimensions": [
            {
                "key": "demand",
                "label": "Demand",
                "points": "80.0",
                "metrics": [
                    {"key": "monthly_units", "value": "900", "sources": 2},
                    {"key": "demand_trend", "value": "0.1", "sources": 1},
                ],
            },
            {
                "key": "competition",
                "label": "Competition opportunity",
                "points": "70.0",
                "metrics": [
                    {"key": "reviews", "value": "180", "sources": 2},
                    {"key": "top_brand_share", "value": "0.3", "sources": 1},
                ],
            },
            {
                "key": "differentiation",
                "label": "Room to do better",
                "points": "60.0",
                "metrics": [{"key": "rating", "value": "4.2", "sources": 2}],
            },
        ],
        "economics": {
            "feasible": True,
            "binding": "margin",
            "headroom": "0.3500",
            "first_order_share": "0.3000",
            "lines": [
                {"key": "price", "amount": "25.00"},
                {"key": "referral", "amount": "-3.75"},
                {"key": "fulfilment", "amount": "-4.00"},
            ],
            "fee_category": {"how": "label", "label": "Home and Kitchen"},
            "size_tier": "Standard",
            "oversize": False,
            "storage_included": True,
            "draft_fees": [],
        },
        "plan": {"defaults": []},
        "findings": [],
        "unknown_points": "35",
    }
    for path, value in changes.items():
        target = detail
        *parents, last = path.split(".")
        for name in parents:
            target = target[name]
        target[last] = value
    return detail


EVIDENCE_KEYS = (
    "price",
    "bsr",
    "monthly_sales",
    "monthly_revenue",
    "review_count",
    "rating",
    "seller_count",
    "fee.referral",
    "fee.fulfilment",
    "fee.storage",
    "calc.cost_ceiling",
    "calc.first_order",
    "calc.demand_trend",
    "calc.top_brand_share",
    "package",
    "plan.capital",
    "plan.ads_share",
)


def stored_facts(**ages):
    return [
        {
            "key": key,
            "label": key.replace("_", " ").title(),
            "kind": "reading",
            "data_class": "user_supplied",
            "source": "Tool export",
            "observed_on": TODAY - timedelta(days=ages.get(key, 0)),
        }
        for key in EVIDENCE_KEYS
    ]


def argue(detail=None, facts=None, status="ranked"):
    found = critique.challenge(detail or stored_detail(), facts or stored_facts(), status, TODAY)
    return found, {doubt.key: doubt for doubt in found.doubts}


def with_metric(key, **changes):
    detail = stored_detail()
    for dimension in detail["dimensions"]:
        for found in dimension["metrics"]:
            if found["key"] == key:
                found.update(changes)
    return detail


def test_a_result_with_nothing_wrong_still_carries_the_doubts_every_result_has():
    found, by_key = argue()
    assert found.verdict == "holds"
    assert sorted(by_key) == ["estimates", "left_out", "one_listing"]
    assert {doubt.severity for doubt in found.doubts} == {"note"}
    assert by_key["estimates"].evidence == ("monthly_sales", "monthly_revenue")
    assert by_key["left_out"].text == (
        "Inbound placement, prep, inspection and other Amazon charges are not in these sums. "
        "Storage is counted for one month."
    )


@pytest.mark.parametrize(
    "change,key,severity",
    [
        ({"figures.monthly_revenue": "40000.00"}, "mismatch", "caution"),
        ({"economics.draft_fees": ["fee.referral"]}, "draft_fees", "caution"),
        ({"economics.fee_category": {"how": "fallback"}}, "fee_category", "caution"),
        ({"economics.fee_category": {"how": "alias", "label": "X"}}, "fee_category", "note"),
        ({"economics.oversize": True, "economics.size_tier": "Bulky"}, "bulky", "caution"),
        ({"economics.headroom": "0.1999"}, "thin_headroom", "caution"),
        ({"economics.binding": "capital"}, "capital_bound", "caution"),
        ({"economics.first_order_share": "0.6000"}, "capital_heavy", "caution"),
        ({"plan.defaults": ["ads_share"]}, "defaults", "note"),
        ({"figures.review_count": 1000, "figures.rating": "4.5"}, "entrenched", "caution"),
        ({"figures.review_count": 29}, "thin_rating", "note"),
        ({"figures.seller_count": 5}, "many_sellers", "note"),
    ],
)
def test_each_weakness_is_named(change, key, severity):
    _, before = argue()
    assert key not in before
    _, by_key = argue(stored_detail(**change))
    assert by_key[key].severity == severity


def test_thresholds_sit_where_they_are_documented():
    # 43% of the price in fees is worth a note; half or more, a caution.
    lines = [
        {"key": "price", "amount": "25.00"},
        {"key": "referral", "amount": "-3.75"},
        {"key": "fulfilment", "amount": "-7.00"},
    ]
    _, by_key = argue(stored_detail(**{"economics.lines": lines}))
    assert by_key["fees_heavy"].severity == "note"
    assert by_key["fees_heavy"].text == (
        "Amazon's referral and fulfilment fees take 43% of the price."
    )
    lines[2] = {"key": "fulfilment", "amount": "-8.75"}
    _, by_key = argue(stored_detail(**{"economics.lines": lines}))
    assert by_key["fees_heavy"].severity == "caution"

    # Exactly a quarter apart is not yet a mismatch: 22,500 against 30,000.
    _, by_key = argue(stored_detail(**{"figures.monthly_revenue": "30000.00"}))
    assert "mismatch" not in by_key
    _, by_key = argue(stored_detail(**{"economics.headroom": "0.2000"}))
    assert "thin_headroom" not in by_key
    _, by_key = argue(stored_detail(**{"economics.first_order_share": "0.5999"}))
    assert "capital_heavy" not in by_key

    falling = argue(with_metric("demand_trend", value="-0.2"))[1]["falling"]
    assert falling.text == "Estimated sales are falling: -20% over 90 days."
    assert "falling" not in argue(with_metric("demand_trend", value="-0.19"))[1]
    dominant = argue(with_metric("top_brand_share", value="0.5"))[1]["dominant_brand"]
    assert dominant.severity == "caution"
    assert "dominant_brand" not in argue(with_metric("top_brand_share", value="0.49"))[1]
    single = argue(with_metric("monthly_units", sources=1))[1]["one_source"]
    assert single.evidence == ("monthly_sales",)

    no_storage = stored_detail(**{"economics.storage_included": False})
    assert argue(no_storage)[1]["left_out"].text.endswith("no storage table is in force.")

    unknown = stored_detail()
    unknown["dimensions"].append(
        {"key": "sourcing", "label": "Sourcing feasibility", "points": None}
    )
    assert argue(unknown)[1]["unknowns"].text.startswith(
        "Not scored for lack of evidence: sourcing feasibility. Each counts as 35 out of 100"
    )


def test_old_figures_are_a_caution_and_an_old_price_is_serious():
    _, by_key = argue(facts=stored_facts(price=30, bsr=30))
    assert "old_figures" not in by_key
    found, by_key = argue(facts=stored_facts(bsr=31, rating=45))
    assert by_key["old_figures"].severity == "caution"
    assert by_key["old_figures"].evidence == ("bsr", "rating")
    assert by_key["old_figures"].text.startswith("The bsr and rating are up to 45 days old.")
    assert found.verdict == "holds"
    found, by_key = argue(facts=stored_facts(price=90))
    assert (by_key["old_figures"].severity, found.verdict) == ("caution", "holds")
    found, by_key = argue(facts=stored_facts(price=91))
    assert (by_key["old_figures"].severity, found.verdict) == ("serious", "weak")
    # The most serious doubt is listed first.
    assert found.doubts[0].key == "old_figures"


def test_three_cautions_make_a_result_weak_and_only_ranked_results_get_a_verdict():
    two = stored_detail(
        **{"economics.draft_fees": ["fee.referral"], "economics.binding": "capital"}
    )
    found, _ = argue(two)
    assert found.verdict == "holds"
    three = stored_detail(
        **{
            "economics.draft_fees": ["fee.referral"],
            "economics.binding": "capital",
            "economics.headroom": "0.1",
        }
    )
    found, _ = argue(three)
    assert found.verdict == "weak"
    assert [doubt.severity for doubt in found.doubts][:3] == ["caution"] * 3
    for status in ("insufficient_evidence", "excluded", "blocked"):
        assert argue(three, status=status)[0].verdict is None

    # A result with no economics is argued against without them.
    found, by_key = argue(stored_detail(economics=None), status="insufficient_evidence")
    assert "left_out" not in by_key and "one_listing" in by_key


def test_a_doubt_cites_only_evidence_that_exists():
    facts = [fact for fact in stored_facts() if fact["key"] != "monthly_revenue"]
    _, by_key = argue(facts=facts)
    assert by_key["estimates"].evidence == ("monthly_sales",)


def test_a_finding_that_cites_missing_evidence_is_taken_out():
    findings = [
        {"key": "units", "text": "About 900 a month.", "evidence": ["monthly_sales"]},
        {"key": "made_up", "text": "Sells well in winter.", "evidence": ["weather"]},
        {"key": "half", "text": "Cheap to make.", "evidence": ["price", "supplier_quote"]},
        {"key": "bare", "text": "A great product.", "evidence": []},
    ]
    kept, dropped, cited = critique.check_citations(findings, {"monthly_sales", "price"})
    assert [finding["key"] for finding in kept] == ["units"]
    assert (dropped, cited) == (3, 4)

    found, _ = argue(stored_detail(findings=findings))
    assert [finding["key"] for finding in found.findings] == ["units"]
    assert (found.dropped, found.cited) == (3, 4)
