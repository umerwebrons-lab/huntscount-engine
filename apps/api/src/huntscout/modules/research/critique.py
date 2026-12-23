"""The case against: every reason a result could be wrong, argued from its own evidence.

A score invites trust. This pass is written to withhold it: it reads a stored opportunity and
its evidence and lists what is old, estimated, assumed, inconsistent or simply not known.
It also checks that every finding still cites evidence that exists; one that does not is
taken out, never repaired.

Pure: it reads only what it is given.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from huntscout.modules.research.analysis import pct, usd, whole

D = Decimal
Severity = Literal["note", "caution", "serious"]

# Readings older than this are named; a price older than the second figure is serious.
OLD_AFTER_DAYS = 30
VERY_OLD_AFTER_DAYS = 90
# Revenue and units-times-price further apart than this do not describe the same listing.
MISMATCH = D("0.25")
ENTRENCHED_REVIEWS = 1000
ENTRENCHED_RATING = D("4.5")
THIN_REVIEWS = 30
MANY_SELLERS = 5
FEES_HEAVY = D("0.40")
FEES_VERY_HEAVY = D("0.50")
THIN_HEADROOM = D("0.20")
CAPITAL_HEAVY = D("0.60")
DOMINANT_BRAND = D("0.50")
FALLING = D("-0.20")
# This many cautions, or one serious doubt, and the result is marked as weak.
WEAK_AT_CAUTIONS = 3
# This many recalls of things of the same name in five years is a caution, not a note.
RECALLS_CAUTION_AT = 5
# Figures read in a month this far above a typical one are a caution; nearer, a note.
SEASON_CAUTION_AT = Decimal("1.5")
MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)

AGEING = ("price", "bsr", "monthly_sales", "monthly_revenue", "review_count", "rating")


@dataclass(frozen=True)
class Doubt:
    key: str
    severity: Severity
    text: str
    evidence: tuple[str, ...] = ()


@dataclass(frozen=True)
class Verdict:
    # None for a result that is not ranked: there is no order to defend.
    verdict: Literal["holds", "weak"] | None
    doubts: tuple[Doubt, ...]
    findings: list[dict[str, Any]]
    # Findings removed because they cited evidence that is not there.
    dropped: int
    cited: int


def _number(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return D(str(value))
    except InvalidOperation:
        return None


def _metric(detail: Mapping[str, Any], key: str) -> Mapping[str, Any] | None:
    for dimension in detail.get("dimensions", []):
        for metric in dimension.get("metrics", []):
            if metric.get("key") == key:
                found: Mapping[str, Any] = metric
                return found
    return None


def _list(names: Sequence[str]) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def check_citations(
    findings: Sequence[Mapping[str, Any]], keys: set[str]
) -> tuple[list[dict[str, Any]], int, int]:
    """Keeps the findings whose every citation exists. Returns them, how many were dropped,
    and how many citations were checked."""
    kept: list[dict[str, Any]] = []
    dropped = 0
    cited = 0
    for finding in findings:
        evidence = list(finding.get("evidence", []))
        cited += len(evidence)
        if evidence and all(key in keys for key in evidence):
            kept.append(dict(finding))
        else:
            dropped += 1
    return kept, dropped, cited


def challenge(
    detail: Mapping[str, Any], facts: Sequence[Mapping[str, Any]], status: str, today: date
) -> Verdict:
    """Argues against one stored opportunity."""
    by_key = {str(fact["key"]): fact for fact in facts}
    figures: Mapping[str, Any] = detail.get("figures", {})
    economics: Mapping[str, Any] | None = detail.get("economics")
    plan: Mapping[str, Any] = detail.get("plan", {})
    doubts: list[Doubt] = []

    def add(key: str, severity: Severity, text: str, *evidence: str) -> None:
        doubts.append(Doubt(key, severity, text, tuple(k for k in evidence if k in by_key)))

    # 1. Age. Prices and ranks move in weeks.
    old: list[tuple[str, int, str]] = []
    for key in AGEING:
        fact = by_key.get(key)
        on = None if fact is None else fact.get("observed_on")
        if isinstance(on, date) and (today - on).days > OLD_AFTER_DAYS:
            old.append((key, (today - on).days, str(fact["label"]).lower() if fact else key))
    if old:
        oldest = max(days for _, days, _ in old)
        price_days = next((days for key, days, _ in old if key == "price"), 0)
        names = _list([label for _, _, label in old])
        add(
            "old_figures",
            "serious" if price_days > VERY_OLD_AFTER_DAYS else "caution",
            f"The {names} {'is' if len(old) == 1 else 'are'} up to {oldest} days old. "
            "Prices and ranks move within weeks; load a newer file or refresh from Amazon.",
            *(key for key, _, _ in old),
        )

    # 2. Estimates are not measurements.
    estimated = [key for key in ("monthly_sales", "monthly_revenue") if key in by_key]
    if estimated:
        source = str(by_key[estimated[0]]["source"])
        add(
            "estimates",
            "note",
            f"Sales and revenue are estimates from {source}. Nobody outside Amazon can count "
            "another seller's sales, and two tools can disagree.",
            *estimated,
        )

    # 3. The estimates should at least agree with each other.
    price = _number(figures.get("price"))
    units = _number(figures.get("monthly_sales"))
    revenue = _number(figures.get("monthly_revenue"))
    if price and units and revenue and revenue > 0:
        implied = price * units
        if abs(implied - revenue) / revenue > MISMATCH:
            add(
                "mismatch",
                "caution",
                f"The revenue estimate of {usd(revenue)} does not match units times price "
                f"({whole(units)} x {usd(price)} = {usd(implied)}). One of the three is off, "
                "or they are from different dates.",
                "monthly_revenue",
                "monthly_sales",
                "price",
            )

    # 4. One source each.
    single = [
        key
        for key, metric in (
            ("monthly_sales", _metric(detail, "monthly_units")),
            ("review_count", _metric(detail, "reviews")),
            ("rating", _metric(detail, "rating")),
        )
        if metric is not None and int(metric.get("sources", 1)) < 2 and key in by_key
    ]
    if single:
        add(
            "one_source",
            "note",
            "Each figure comes from a single source. A second source that agrees would raise "
            "the confidence.",
            *single,
        )

    # 5. Fees.
    if economics is not None:
        drafts = [str(key) for key in economics.get("draft_fees", []) if key in by_key]
        if drafts:
            add(
                "draft_fees",
                "caution",
                "The fees come from tables that have not been confirmed against Amazon's own "
                "pages. Confirm them under Reference data.",
                *drafts,
            )
        category: Mapping[str, Any] = economics.get("fee_category") or {}
        if category.get("how") == "fallback":
            add(
                "fee_category",
                "caution",
                "The category was not recognised, so the referral fee uses the fee table's "
                "catch-all row. Some categories are charged more.",
                "fee.referral",
            )
        elif category.get("how") == "alias":
            add(
                "fee_category",
                "note",
                f'The fee category "{category.get("label", "")}" was matched from the '
                "catalog's category name. Check it before relying on the referral fee.",
                "fee.referral",
            )
        left_out = (
            "Inbound placement, prep, inspection and other Amazon charges are not in these sums."
        )
        left_out += (
            " Storage is counted for one month."
            if economics.get("storage_included")
            else " Storage is not counted either: no storage table is in force."
        )
        add("left_out", "note", left_out, "calc.cost_ceiling")

        fee_share = None
        referral = next(
            (
                D(str(line["amount"]))
                for line in economics.get("lines", [])
                if line["key"] == "referral"
            ),
            None,
        )
        fulfilment = next(
            (
                D(str(line["amount"]))
                for line in economics.get("lines", [])
                if line["key"] == "fulfilment"
            ),
            None,
        )
        if price and referral is not None and fulfilment is not None:
            fee_share = -(referral + fulfilment) / price
        if fee_share is not None and fee_share >= FEES_HEAVY:
            add(
                "fees_heavy",
                "caution" if fee_share >= FEES_VERY_HEAVY else "note",
                f"Amazon's referral and fulfilment fees take {pct(fee_share)} of the price.",
                "fee.referral",
                "fee.fulfilment",
                "price",
            )
        tier = str(economics.get("size_tier") or "")
        if tier and economics.get("oversize"):
            add(
                "bulky",
                "caution",
                f"The package falls in the {tier} size tier: fulfilment, storage and freight "
                "all cost more for it.",
                "fee.fulfilment",
                "package",
            )
        headroom = _number(economics.get("headroom"))
        if economics.get("feasible") and headroom is not None and headroom < THIN_HEADROOM:
            add(
                "thin_headroom",
                "caution",
                f"The cost limit is only {pct(headroom)} of the price, which leaves little "
                "room for the product, freight and duty.",
                "calc.cost_ceiling",
            )
        share = _number(economics.get("first_order_share"))
        if economics.get("binding") == "capital":
            add(
                "capital_bound",
                "caution",
                "A first order at the cost limit would take all of your capital, leaving "
                "nothing for samples, photography, advertising or a second order.",
                "calc.first_order",
                "plan.capital",
            )
        elif share is not None and share >= CAPITAL_HEAVY:
            add(
                "capital_heavy",
                "caution",
                f"A first order at the cost limit would take {pct(share)} of your capital.",
                "calc.first_order",
                "plan.capital",
            )

    # 6. Planning figures nobody chose.
    defaults = [str(name) for name in plan.get("defaults", [])]
    if defaults:
        words = {
            "ads_share": "advertising as a share of sales",
            "return_rate": "the share of units returned",
            "first_order_units": "the size of a first order",
        }
        named = _list([words.get(name, name) for name in defaults])
        add(
            "defaults",
            "note",
            f"The mission did not set {named}; defaults were used. Set your own figures in "
            "the mission and the cost limit follows them.",
            *(f"plan.{name}" for name in defaults),
        )

    # 7. The listing itself.
    reviews = _number(figures.get("review_count"))
    rating = _number(figures.get("rating"))
    if (
        reviews is not None
        and rating is not None
        and reviews >= ENTRENCHED_REVIEWS
        and rating >= ENTRENCHED_RATING
    ):
        add(
            "entrenched",
            "caution",
            f"A listing with {whole(reviews)} reviews at {rating.normalize():f} stars is hard "
            "to catch up with.",
            "review_count",
            "rating",
        )
    if rating is not None and reviews is not None and reviews < THIN_REVIEWS:
        add(
            "thin_rating",
            "note",
            f"A rating from {whole(reviews)} reviews can move a lot with a few more.",
            "rating",
            "review_count",
        )
    sellers = _number(figures.get("seller_count"))
    if sellers is not None and sellers >= MANY_SELLERS:
        add(
            "many_sellers",
            "note",
            f"{whole(sellers)} sellers share this listing. That is usual where a known brand "
            "is resold, which is a different business from a private label.",
            "seller_count",
        )
    trend = _metric(detail, "demand_trend")
    trend_value = None if trend is None else _number(trend.get("value"))
    if trend_value is not None and trend_value <= FALLING:
        add(
            "falling",
            "caution",
            f"Estimated sales are falling: {pct(trend_value)} over 90 days.",
            "calc.demand_trend",
        )
    brand = _metric(detail, "top_brand_share")
    brand_share = None if brand is None else _number(brand.get("value"))
    if brand_share is not None and brand_share >= DOMINANT_BRAND:
        add(
            "dominant_brand",
            "caution",
            f"One brand takes {pct(brand_share)} of the category's estimated revenue in your "
            "catalog.",
            "calc.top_brand_share",
        )

    # 8. The rules this kind of product may fall under.
    checked: Mapping[str, Any] | None = detail.get("compliance")
    if checked:
        matched = list(checked.get("matched", []))
        duties = [rule for rule in matched if rule.get("requires")]
        scope = [rule for rule in matched if not rule.get("requires")]
        if duties:
            add(
                "regulated",
                "caution",
                f"Rules for {_list([str(rule.get('named', '')) for rule in duties])} may "
                "apply to it. What they ask for is not in the cost limit, nor in the time it "
                "takes to launch.",
                *(str(rule.get("evidence", "")) for rule in duties),
            )
        if scope:
            add(
                "regulated_scope",
                "note",
                f"Rules for {_list([str(rule.get('named', '')) for rule in scope])} may "
                "apply to it, and the page that was read does not say what a seller must do. "
                "Nothing for them is in the sums.",
                *(str(rule.get("evidence", "")) for rule in scope),
            )
        for gap in checked.get("gaps", []):
            add(
                f"no_rule_{gap.get('key', '')}",
                "caution",
                f'Its {gap.get("where", "name")} contains "{gap.get("word", "")}". '
                f"{gap.get('text', '')}",
                str(gap.get("evidence", "")),
            )
        beyond = [str(gap.get("named", "")) for gap in checked.get("standing", [])]
        add(
            "rules_limits",
            "note",
            "The rule check compares words in the name and category with "
            f"{checked.get('rules_checked', 0)} rules read from regulators' pages. A product "
            "it does not flag is not cleared"
            + (f", and it knows nothing of {_list(beyond)}." if beyond else "."),
            "rule.set",
        )

    # 9. Recalls of things of this name.
    recalls = detail.get("recalls") or {}
    if recalls:
        searched, number = str(recalls.get("words", "")), int(recalls.get("count", 0))
        if number == 0:
            add(
                "recalls_words",
                "note",
                f'No recall was found for "{searched}". Those words were worked out from the '
                "name by rule, so this is a search that found nothing, not a safety record.",
                "recalls.count",
            )
        else:
            more = "At least " if recalls.get("capped") else ""
            counted = f"{number} recall" + ("" if number == 1 else "s")
            add(
                "recalls_found",
                "caution" if number >= RECALLS_CAUTION_AT else "note",
                f'{more}{counted} of products named "{searched}" since '
                f"{recalls.get('since', '')}. Read what went wrong in them before settling on "
                "a design or a supplier.",
                "recalls.count",
            )

    # 10. Sales read at the busy time of year.
    interest = detail.get("interest") or {}
    busy = [int(month) for month in interest.get("peak_months") or []]
    read_on = str((detail.get("figures") or {}).get("observed_on") or "")
    if busy and len(read_on) >= 7 and read_on[5:7].isdigit():
        month = int(read_on[5:7])
        index = {int(s["month"]): str(s["index"]) for s in interest.get("seasonality", [])}
        if month in busy:
            strong = (_number(index.get(month)) or D(0)) >= SEASON_CAUTION_AT
            add(
                "seasonal_reading",
                "caution" if strong else "note",
                f"The figures were read in {MONTHS[month - 1]}, when interest in this kind of "
                f"thing runs at {index.get(month, 'more than 1.15')} times a typical month. "
                "Twelve months of sales may come to less than twelve times this one.",
                "interest.peak",
            )
        else:
            add(
                "seasonal",
                "note",
                f"Interest in this kind of thing is seasonal, highest in {MONTHS[busy[0] - 1]}. "
                f"The sales figures are one reading, taken in {MONTHS[month - 1]}.",
                "interest.peak",
            )

    # 11. What is not known at all.
    unknown = [
        str(d.get("label", d.get("key", "")))
        for d in detail.get("dimensions", [])
        if d.get("points") is None
    ]
    if unknown:
        add(
            "unknowns",
            "note",
            f"Not scored for lack of evidence: {_list([name.lower() for name in unknown])}. "
            f"Each counts as {detail.get('unknown_points', '35')} out of 100 in the score until "
            "evidence arrives, and the range shows what it could be worth.",
        )
    add(
        "one_listing",
        "note",
        "This is one listing, not a market. Its figures say what this seller achieves, not "
        "what a newcomer would.",
    )

    findings, dropped, cited = check_citations(detail.get("findings", []), set(by_key))
    cautions = sum(1 for doubt in doubts if doubt.severity == "caution")
    serious = any(doubt.severity == "serious" for doubt in doubts)
    verdict: Literal["holds", "weak"] | None = None
    if status == "ranked":
        verdict = "weak" if serious or cautions >= WEAK_AT_CAUTIONS else "holds"
    order = {"serious": 0, "caution": 1, "note": 2}
    doubts.sort(key=lambda doubt: order[doubt.severity])
    return Verdict(verdict, tuple(doubts), findings, dropped, cited)
