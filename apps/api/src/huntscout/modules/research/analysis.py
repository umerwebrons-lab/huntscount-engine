"""From a product's figures to an opportunity: metrics, evidence, findings and what is missing.

Everything here works from what the workspace already holds: the catalog's dated readings,
the fee tables and the mission's planning figures. Nothing is fetched and nothing is guessed.
A figure that is not known stays out, the dimension it belongs to is scored as unknown, and
the result says what would make it known.

Every sentence produced here names the evidence it rests on, by key.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal, Protocol

from pydantic import ValidationError

from huntscout.modules.catalog.service import ProductOut, SnapshotOut
from huntscout.modules.compliance import rules as compliance
from huntscout.modules.finance import fees
from huntscout.modules.finance.money import exact
from huntscout.modules.profitlab import reference
from huntscout.modules.research import kind, screen
from huntscout.modules.research.economics import AmazonFees, Economics, Plan, cost_ceiling
from huntscout.modules.scoring import engine as scoring
from huntscout.modules.scoring.profile import Profile

D = Decimal
_CENT = D("0.01")
# Readings from another source count as agreeing when they are this close and this recent.
AGREE_WITHIN = D("0.15")
AGREE_DAYS = 30
# History is looked at this far back.
HISTORY_DAYS = 180
# A trend needs two estimates from the same source at least this far apart.
TREND_MIN_DAYS = 28
# Steadiness needs this many readings over at least this many days.
STEADY_MIN_READINGS = 3
STEADY_MIN_DAYS = 30
# The largest brand's share needs this many products of the category with a brand and revenue.
PEERS_MIN = 5

SOURCE_NAMES = {
    "csv_import": "Imported file",
    "manual": "Entered by hand",
    "amazon_sp_api": "Amazon Selling Partner API",
}
FIGURE_LABELS = {
    "price": "Price",
    "rating": "Star rating",
    "review_count": "Reviews",
    "bsr": "Sales rank",
    "monthly_sales": "Units sold a month",
    "monthly_revenue": "Revenue a month",
    "seller_count": "Sellers on the listing",
}

# Amazon's department names, as they appear in sales ranks, and the row of the referral fee
# table each falls under. Only departments with one unmistakable row are listed; a department
# that spans rows with different rates (clothing, electronics, appliances) is left out, and
# the product then takes the table's own catch-all row, marked as an assumption.
FEE_ALIASES = {
    "home and kitchen": "home_kitchen",
    "kitchen and dining": "home_kitchen",
    "tools and home improvement": "tools_home_improvement",
    "sports and outdoors": "sports_outdoors",
    "toys and games": "toys_games",
    "pet supplies": "pet_products",
    "pet products": "pet_products",
    "office products": "office_products",
    "patio lawn and garden": "lawn_garden",
    "lawn and garden": "lawn_garden",
    "garden and outdoor": "lawn_garden",
    "automotive": "automotive_powersports",
    "beauty and personal care": "beauty_health_personal_care",
    "health and household": "beauty_health_personal_care",
    "health and personal care": "beauty_health_personal_care",
    "baby": "baby_products",
    "baby products": "baby_products",
    "grocery and gourmet food": "grocery_gourmet",
    "industrial and scientific": "business_industrial_scientific",
    "musical instruments": "musical_instruments_av",
    "video games": "video_games_accessories",
}
FEE_FALLBACK = "everything_else"


# --- what comes out ------------------------------------------------------------------------


@dataclass(frozen=True)
class Fact:
    """One piece of evidence: a value, where it came from and when it was true."""

    key: str
    label: str
    value: str
    kind: Literal["reading", "table", "plan", "calculation", "rule", "lookup"]
    data_class: str
    source: str
    observed_on: date | None = None
    method: str = ""
    inputs: tuple[str, ...] = ()


@dataclass(frozen=True)
class Finding:
    key: str
    dimension: str
    text: str
    evidence: tuple[str, ...]


@dataclass(frozen=True)
class Lever:
    """Something that would change the score, or how far it can be trusted."""

    dimension: str
    text: str


@dataclass(frozen=True)
class Peers:
    """The other products of the same category in the workspace's catalog."""

    category: str
    count: int
    with_revenue: int
    top_brand: str | None
    top_brand_share: Decimal | None
    median_reviews: int | None
    median_price: Decimal | None
    median_age_days: int | None


@dataclass(frozen=True)
class FeeCategory:
    key: str
    label: str
    # label: the catalog's category is the table's own name for the row. alias: matched
    # through a known department name. fallback: not recognised; the catch-all row.
    how: Literal["label", "alias", "fallback"]
    matched: str


@dataclass(frozen=True)
class RecallCount:
    """What one search of the published recalls found for one kind of product."""

    words: str
    # Recalls dated on this day or later are counted.
    since: date
    count: int
    # True when there may be more than were counted: the source lists only its newest.
    capped: bool
    retrieved_on: date
    source: str
    url: str
    # The newest of them: number, date, title and a link to the commission's page.
    latest: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True)
class InterestSeen:
    """Three years of page views of the article named as a kind of product is, if any."""

    words: str
    # None when no article has exactly that name.
    article: str | None
    url: str = ""
    source: str = ""
    retrieved_on: date | None = None
    # ("2026-11", views), oldest first.
    months: tuple[tuple[str, int], ...] = ()
    # (calendar month, views in it over a typical month), when two years or more are known.
    seasonality: tuple[tuple[int, str], ...] = ()
    # Calendar months at least 15% above a typical month, strongest first.
    peak_months: tuple[int, ...] = ()
    # The newest month and its views, when the source had not finished counting it.
    left_out: tuple[str, int] | None = None


@dataclass(frozen=True)
class Setting:
    """What holds for every product of one run."""

    today: date
    plan: Plan
    # The planning figures the mission left to their defaults.
    defaults: frozenset[str]
    risk_tolerance: str
    fulfilment: str
    profile: Profile
    # The rules products are compared with, and the regulated kinds the mission allows.
    rules: compliance.RuleSet = compliance.CURRENT
    allowed: frozenset[str] = frozenset()
    # What the run's searches of the published recalls found, by the words searched.
    recalls: Mapping[str, RecallCount] = field(default_factory=dict)
    # What the run read about public interest, by the same words.
    interest: Mapping[str, InterestSeen] = field(default_factory=dict)


@dataclass(frozen=True)
class Analysed:
    asin: str
    title: str
    brand: str
    category: str
    result: scoring.Result
    economics: Economics | None
    economics_unavailable: str | None
    fee_category: FeeCategory | None
    size_tier: str | None
    # True when the fee table puts the package outside the standard sizes.
    oversize: bool
    storage_included: bool
    # The fee evidence that comes from a table nobody has confirmed yet.
    draft_fees: tuple[str, ...]
    peers: Peers | None
    facts: tuple[Fact, ...]
    findings: tuple[Finding, ...]
    levers: tuple[Lever, ...]
    # For each metric, the evidence it was taken from and how to show its value.
    cites: dict[str, tuple[str, ...]]
    shown: dict[str, str]
    figures: dict[str, Any]
    # The rules and the gaps the product's name and category point at.
    compliance: dict[str, Any]
    # What a search of the published recalls found for this kind of product, if one ran.
    recalls: dict[str, Any] | None = None
    # Public interest in this kind of product over three years, if it was read.
    interest: dict[str, Any] | None = None


class FeeSource(Protocol):
    @property
    def missing(self) -> list[str]: ...
    def referral_categories(self) -> list[tuple[str, str]]: ...
    def find(
        self,
        package: fees.Package,
        price: Decimal,
        category: str | None,
        product_type: str = "standard",
        months_stored: Decimal = D(1),
    ) -> reference.Found: ...


# --- words ---------------------------------------------------------------------------------


def usd(value: Decimal) -> str:
    return f"${value.quantize(_CENT, ROUND_HALF_UP):,.2f}"


def whole(value: Decimal | int) -> str:
    return f"{int(D(value).to_integral_value(ROUND_HALF_UP)):,}"


def pct(value: Decimal) -> str:
    """A share as a whole percentage; one decimal below 10%."""
    hundred = value * 100
    if abs(hundred) < 10 and hundred != hundred.to_integral_value():
        return f"{hundred.quantize(D('0.1'), ROUND_HALF_UP)}%"
    return f"{int(hundred.to_integral_value(ROUND_HALF_UP))}%"


def plain(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _count(number: int, one: str, many: str) -> str:
    return f"{whole(number)} {one if number == 1 else many}"


def _normal(name: str) -> str:
    name = name.casefold().replace("&", " and ")
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", name).split())


# --- fees ----------------------------------------------------------------------------------


def fee_category(category: str, known: Sequence[tuple[str, str]]) -> FeeCategory | None:
    """The row of the referral fee table a catalog category falls under, and how it was found."""
    labels = {_normal(label): (key, label) for key, label in known}
    keys = dict(known)
    for level in screen.levels(category):
        name = _normal(level)
        if name in labels:
            key, label = labels[name]
            return FeeCategory(key, label, "label", level)
        alias = FEE_ALIASES.get(name)
        if alias in keys:
            return FeeCategory(alias, keys[alias], "alias", level)
    if FEE_FALLBACK in keys:
        return FeeCategory(FEE_FALLBACK, keys[FEE_FALLBACK], "fallback", category.strip())
    return None


# --- peers ---------------------------------------------------------------------------------


def _median(values: Sequence[Decimal]) -> Decimal:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) / 2


@exact
def peers_by_category(products: Sequence[ProductOut], today: date) -> dict[str, Peers]:
    """What each category of the catalog looks like, from the products the workspace holds."""
    groups: dict[str, list[ProductOut]] = {}
    for product in products:
        name = product.category.strip()
        if name:
            groups.setdefault(name.casefold(), []).append(product)
    found: dict[str, Peers] = {}
    for key, group in groups.items():
        earning = [p for p in group if p.monthly_revenue is not None and p.brand.strip()]
        by_brand: dict[str, tuple[str, Decimal]] = {}
        for p in earning:
            brand = p.brand.strip()
            name, total = by_brand.get(brand.casefold(), (brand, D(0)))
            by_brand[brand.casefold()] = (name, total + (p.monthly_revenue or D(0)))
        revenue = sum((total for _, total in by_brand.values()), D(0))
        top_brand: str | None = None
        top_share: Decimal | None = None
        median_age: int | None = None
        if len(earning) >= PEERS_MIN and len(by_brand) >= 2 and revenue > 0:
            top_brand, top = max(by_brand.values(), key=lambda item: (item[1], item[0]))
            top_share = top / revenue
            ages = [
                D((today - p.figures["monthly_revenue"].on).days)
                for p in earning
                if "monthly_revenue" in p.figures
            ]
            median_age = int(_median(ages)) if ages else None
        reviews = [D(p.review_count) for p in group if p.review_count is not None]
        prices = [p.price for p in group if p.price is not None]
        found[key] = Peers(
            category=group[0].category.strip(),
            count=len(group),
            with_revenue=len(earning),
            top_brand=top_brand,
            top_brand_share=top_share,
            median_reviews=int(_median(reviews)) if reviews else None,
            median_price=_median(prices) if prices else None,
            median_age_days=median_age,
        )
    return found


# --- history -------------------------------------------------------------------------------


def _sources(history: Sequence[SnapshotOut], name: str, value: Decimal, on: date) -> int:
    """How many sources gave about this value around this date."""
    agreeing: set[tuple[str, str]] = set()
    for reading in history:
        other = getattr(reading, name)
        if other is None or not on - timedelta(days=AGREE_DAYS) <= reading.observed_on <= on:
            continue
        gap = abs(D(other) - value)
        if gap <= abs(value) * AGREE_WITHIN:
            agreeing.add((reading.source, reading.source_label.casefold()))
    return max(1, len(agreeing))


@dataclass(frozen=True)
class Trend:
    per_90_days: Decimal
    change: Decimal
    days: int
    newest: SnapshotOut
    base: SnapshotOut


def _trend(history: Sequence[SnapshotOut]) -> Trend | None:
    """The change in one source's sales estimate. Two tools' estimates are never compared."""
    rows = [reading for reading in history if reading.monthly_sales is not None]
    if len(rows) < 2:
        return None
    newest = rows[-1]
    earlier = [
        reading
        for reading in rows[:-1]
        if reading.source == newest.source
        and reading.source_label.casefold() == newest.source_label.casefold()
        and TREND_MIN_DAYS <= (newest.observed_on - reading.observed_on).days <= HISTORY_DAYS
    ]
    if not earlier:
        return None
    base = min(earlier, key=lambda r: abs((newest.observed_on - r.observed_on).days - 90))
    if not base.monthly_sales or newest.monthly_sales is None:
        return None
    days = (newest.observed_on - base.observed_on).days
    change = (D(newest.monthly_sales) - D(base.monthly_sales)) / D(base.monthly_sales)
    return Trend(change * 90 / days, change, days, newest, base)


@dataclass(frozen=True)
class Swing:
    """How far a figure moved around its average: the standard deviation over the mean."""

    value: Decimal
    readings: int
    days: int
    newest: date
    observed: bool


def _swing(history: Sequence[SnapshotOut], name: str) -> Swing | None:
    by_date: dict[date, tuple[Decimal, str]] = {}
    for reading in history:
        value = getattr(reading, name)
        if value is not None:
            by_date[reading.observed_on] = (D(value), reading.source)
    if len(by_date) < STEADY_MIN_READINGS:
        return None
    dates = sorted(by_date)
    days = (dates[-1] - dates[0]).days
    if days < STEADY_MIN_DAYS:
        return None
    values = [by_date[day][0] for day in dates]
    mean = sum(values, D(0)) / len(values)
    if mean <= 0:
        return None
    variance = sum(((value - mean) ** 2 for value in values), D(0)) / len(values)
    return Swing(
        value=variance.sqrt() / mean,
        readings=len(values),
        days=days,
        newest=dates[-1],
        observed=all(by_date[day][1] == "amazon_sp_api" for day in dates),
    )


# --- one product ---------------------------------------------------------------------------


@dataclass
class _Work:
    """What is gathered about one product on the way to its score."""

    setting: Setting
    facts: dict[str, Fact] = field(default_factory=dict)
    metrics: dict[str, scoring.Metric] = field(default_factory=dict)
    cites: dict[str, tuple[str, ...]] = field(default_factory=dict)
    shown: dict[str, str] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    levers: list[Lever] = field(default_factory=list)
    gates: list[scoring.Gate] = field(default_factory=list)
    draft_fees: list[str] = field(default_factory=list)
    oversize: bool = False

    def fact(self, fact: Fact) -> str:
        self.facts[fact.key] = fact
        return fact.key

    def metric(
        self, key: str, value: Decimal, data_class: str, age: int | None, sources: int, shown: str
    ) -> None:
        self.metrics[key] = scoring.Metric(value, data_class, age, sources)
        self.shown[key] = shown

    def weakest(self, *classes: str) -> str:
        weights = self.setting.profile.class_weights
        return min(classes, key=lambda name: weights[name])

    def find(self, key: str, dimension: str, text: str, *evidence: str) -> None:
        self.findings.append(Finding(key, dimension, text, tuple(evidence)))

    def lever(self, dimension: str, text: str) -> None:
        self.levers.append(Lever(dimension, text))


@dataclass(frozen=True)
class _Reading:
    value: Decimal
    data_class: str
    age: int
    sources: int
    on: date
    source: str


def _reading(
    work: _Work, product: ProductOut, history: Sequence[SnapshotOut], name: str, text: str
) -> _Reading | None:
    """Records one current figure as evidence. None when the figure is not known."""
    raw = getattr(product, name)
    if raw is None:
        return None
    value = D(raw)
    info = product.figures.get(name)
    today = work.setting.today
    if info is None:
        # Cannot happen for a figure the catalog recorded; kept so that nothing is assumed.
        on = product.observed_on or today
        data_class, source = "user_supplied", "Your catalog"
    else:
        on, data_class = info.on, info.data_class
        source = info.label or SOURCE_NAMES.get(info.source, "Your catalog")
    work.fact(
        Fact(
            key=name,
            label=FIGURE_LABELS[name],
            value=text,
            kind="reading",
            data_class=data_class,
            source=source,
            observed_on=on,
        )
    )
    age = max(0, (today - on).days)
    return _Reading(value, data_class, age, _sources(history, name, value, on), on, source)


def _plan_facts(work: _Work) -> None:
    plan, defaults = work.setting.plan, work.setting.defaults

    def add(name: str, label: str, value: str) -> None:
        default = name in defaults
        work.fact(
            Fact(
                key=f"plan.{name}",
                label=label,
                value=value,
                kind="plan",
                data_class="assumption" if default else "plan",
                source=(
                    "A default: the mission did not set it" if default else "Set in the mission"
                ),
            )
        )

    add("capital", "Capital available", usd(plan.capital))
    add("target_margin", "Margin wanted after ads", pct(plan.target_margin))
    add("ads_share", "Advertising, as a share of sales", pct(plan.ads_share))
    add("return_rate", "Units returned", pct(plan.return_rate))
    add("first_order_units", "Units in a first order", whole(plan.first_order_units))
    if plan.landed_cost_share is not None:
        add("landed_cost_share", "Your guess at the landed cost", pct(plan.landed_cost_share))


def _package(product: ProductOut) -> fees.Package | None:
    length, width, height, weight = (
        product.length_in,
        product.width_in,
        product.height_in,
        product.weight_lb,
    )
    if length is None or width is None or height is None or weight is None:
        return None
    try:
        return fees.Package(length_in=length, width_in=width, height_in=height, weight_lb=weight)
    except ValidationError:  # a side or the weight is zero
        return None


def _demand(work: _Work, product: ProductOut, history: Sequence[SnapshotOut]) -> None:
    sales = _reading(
        work,
        product,
        history,
        "monthly_sales",
        "" if product.monthly_sales is None else whole(product.monthly_sales),
    )
    revenue = _reading(
        work,
        product,
        history,
        "monthly_revenue",
        "" if product.monthly_revenue is None else usd(product.monthly_revenue),
    )
    price = work.facts.get("price")
    if sales is not None:
        work.metric(
            "monthly_units",
            sales.value,
            sales.data_class,
            sales.age,
            sales.sources,
            f"{whole(sales.value)} a month",
        )
        work.cites["monthly_units"] = ("monthly_sales",)
        work.find(
            "units",
            "demand",
            f"About {whole(sales.value)} units a month, by the estimate of {sales.source} "
            f"for {sales.on.isoformat()}. It is an estimate, not a count.",
            "monthly_sales",
        )
    elif revenue is not None and price is not None and product.price:
        units = revenue.value / product.price
        key = work.fact(
            Fact(
                key="calc.monthly_units",
                label="Units sold a month",
                value=whole(units),
                kind="calculation",
                data_class="derived",
                source="Calculated",
                method="Estimated revenue a month divided by the price.",
                inputs=("monthly_revenue", "price"),
            )
        )
        price_age = max(0, (work.setting.today - (price.observed_on or work.setting.today)).days)
        work.metric(
            "monthly_units",
            units,
            work.weakest(revenue.data_class, price.data_class),
            max(revenue.age, price_age),
            revenue.sources,
            f"{whole(units)} a month",
        )
        work.cites["monthly_units"] = (key, "monthly_revenue", "price")
        work.find(
            "units",
            "demand",
            f"About {whole(units)} units a month, worked out from an estimated revenue of "
            f"{usd(revenue.value)} at {usd(product.price)}. It rests on an estimate.",
            key,
            "monthly_revenue",
            "price",
        )
    else:
        work.lever(
            "demand",
            "No sales estimate is known for this listing. Import a file that has units or "
            "revenue a month for it.",
        )
        return

    trend = _trend(history)
    if trend is None:
        work.lever(
            "demand",
            "Sales estimates from the same source on two dates at least four weeks apart "
            "would show whether demand is rising or falling.",
        )
        return
    tool = trend.newest.source_label or SOURCE_NAMES.get(trend.newest.source, "One source")
    key = work.fact(
        Fact(
            key="calc.demand_trend",
            label="Change in estimated sales",
            value=f"{'+' if trend.change >= 0 else ''}{pct(trend.change)} in {trend.days} days",
            kind="calculation",
            data_class="derived",
            source="Calculated",
            observed_on=trend.newest.observed_on,
            method=(
                f"{tool} estimated {whole(trend.base.monthly_sales or 0)} units a month on "
                f"{trend.base.observed_on.isoformat()} and "
                f"{whole(trend.newest.monthly_sales or 0)} on "
                f"{trend.newest.observed_on.isoformat()}. Scored as the change over 90 days."
            ),
            inputs=("monthly_sales",),
        )
    )
    age = max(0, (work.setting.today - trend.newest.observed_on).days)
    sign = "+" if trend.per_90_days >= 0 else ""
    work.metric(
        "demand_trend",
        trend.per_90_days,
        "provider_estimate",
        age,
        1,
        f"{sign}{pct(trend.per_90_days)} over 90 days",
    )
    work.cites["demand_trend"] = (key,)
    direction = "rose" if trend.change > 0 else "fell" if trend.change < 0 else "did not change"
    amount = "" if trend.change == 0 else f" {pct(abs(trend.change))}"
    work.find(
        "trend",
        "demand",
        f"Estimated sales {direction}{amount} in the {trend.days} days to "
        f"{trend.newest.observed_on.isoformat()}.",
        key,
    )


def _economics(
    work: _Work, product: ProductOut, book: FeeSource, price: _Reading | None
) -> tuple[Economics | None, str | None, FeeCategory | None, str | None, bool]:
    """Works out the cost ceiling, or says why it cannot be worked out."""
    setting = work.setting
    plan = setting.plan

    def missing(reason: str, lever: str) -> tuple[None, str, None, None, bool]:
        work.lever("profitability", lever)
        return None, reason, None, None, False

    if setting.fulfilment != "FBA":
        return missing(
            "The mission sells with its own shipping, and its pick, pack and postage costs "
            "are not known here.",
            "Fees are worked out for Fulfilment by Amazon only. Model your own shipping in "
            "the Profit Lab.",
        )
    if price is None or not product.price:
        return missing("No price is known.", "A price is needed to work out fees and profit.")
    package = _package(product)
    if package is None:
        return missing(
            "The package size and weight are not known, so the fulfilment fee cannot be looked up.",
            "Add the package size and weight on the product page, or refresh the product "
            "from Amazon. Fees and the cost limit follow from them.",
        )
    gaps = [what for what in book.missing if what != "storage fee"]
    if gaps:
        return missing(
            f"No {' or '.join(gaps)} table is in force.",
            "Import the fee tables under Reference data. Fees and the cost limit follow from them.",
        )
    chosen = fee_category(product.category, book.referral_categories())
    if chosen is None:
        return missing(
            "The referral fee table has no row this product could fall under.",
            "Add a catch-all row to the referral fee table under Reference data.",
        )
    found = book.find(package, product.price, chosen.key)
    if found.fulfilment is None or found.fulfilment_table is None:
        return missing(
            found.fulfilment_unavailable or "The fulfilment fee could not be looked up.",
            "Check the fulfilment fee table under Reference data against this product's size.",
        )
    if found.referral is None or found.referral_fee is None or found.referral_table is None:
        return missing(
            found.referral_unavailable or "The referral fee could not be looked up.",
            "Check the referral fee table under Reference data.",
        )

    work.fact(
        Fact(
            key="package",
            label="Package size and weight",
            value=(
                f"{plain(package.length_in)} x {plain(package.width_in)} x "
                f"{plain(package.height_in)} in, {plain(package.weight_lb)} lb"
            ),
            kind="reading",
            data_class="user_supplied",
            source="Product details in your catalog",
        )
    )
    referral_class = (
        "assumption" if chosen.how == "fallback" else reference.data_class(found.referral_table)
    )
    how = {
        "label": f'The catalog names the category "{chosen.matched}".',
        "alias": f'Matched from the catalog\'s category "{chosen.matched}".',
        "fallback": (
            f'The catalog\'s category "{chosen.matched}" is not one the fee table names, so '
            "the table's catch-all row is used. The real fee may differ."
            if chosen.matched
            else "The product has no category, so the fee table's catch-all row is used. "
            "The real fee may differ."
        ),
    }[chosen.how]
    work.fact(
        Fact(
            key="fee.referral",
            label="Amazon referral fee",
            value=f"{usd(found.referral_fee)} ({chosen.label})",
            kind="table",
            data_class=referral_class,
            source=reference.describe(found.referral_table),
            method=how,
            inputs=("price",),
        )
    )
    work.fact(
        Fact(
            key="fee.fulfilment",
            label="FBA fulfilment fee",
            value=f"{usd(found.fulfilment.fee)} ({found.fulfilment.size_tier_label})",
            kind="table",
            data_class=reference.data_class(found.fulfilment_table),
            source=reference.describe(found.fulfilment_table),
            method=(
                f"Size tier {found.fulfilment.size_tier_label} at a shipping weight of "
                f"{plain(found.fulfilment.shipping_weight_lb.quantize(_CENT, ROUND_HALF_UP))} lb."
            ),
            inputs=("package", "price"),
        )
    )
    for key, table in (
        ("fee.referral", found.referral_table),
        ("fee.fulfilment", found.fulfilment_table),
    ):
        if reference.data_class(table) == "assumption":
            work.draft_fees.append(key)
    work.oversize = found.fulfilment.storage_class != "standard"
    inputs = ["price", "package", "fee.referral", "fee.fulfilment"]
    classes = [
        price.data_class,
        "user_supplied",
        referral_class,
        reference.data_class(found.fulfilment_table),
    ]
    storage_included = found.storage_per_unit is not None and found.storage_table is not None
    if found.storage_per_unit is not None and found.storage_table is not None:
        work.fact(
            Fact(
                key="fee.storage",
                label="Storage for one month",
                value=usd(found.storage_per_unit),
                kind="table",
                data_class=reference.data_class(found.storage_table),
                source=reference.describe(found.storage_table),
                method="The package's volume at this month's rate, for one month in storage.",
                inputs=("package",),
            )
        )
        inputs.append("fee.storage")
        classes.append(reference.data_class(found.storage_table))
        if reference.data_class(found.storage_table) == "assumption":
            work.draft_fees.append("fee.storage")

    eco = cost_ceiling(
        product.price,
        AmazonFees(found.referral, found.fulfilment.fee, found.storage_per_unit),
        plan,
    )
    plans = ["plan.target_margin", "plan.ads_share", "plan.return_rate"]
    weakest = work.weakest(*classes)
    margin = pct(plan.target_margin)

    if not eco.feasible:
        key = work.fact(
            Fact(
                key="calc.cost_ceiling",
                label="Highest landed cost",
                value="None",
                kind="calculation",
                data_class="derived",
                source="Calculated",
                method=(
                    f"At this price, fees, advertising and returns leave less than a margin "
                    f"of {margin}, even for a product that cost nothing."
                ),
                inputs=(*inputs, *plans),
            )
        )
        reason = (
            f"At {usd(product.price)}, Amazon's fees, advertising and returns leave no room "
            f"for the product at a margin of {margin}."
        )
        work.gates.append(scoring.Gate("no_margin", "excluded", reason))
        work.find("ceiling", "profitability", reason, key, *inputs, *plans)
        return eco, None, chosen, found.fulfilment.size_tier_label, storage_included

    key = work.fact(
        Fact(
            key="calc.cost_ceiling",
            label="Highest landed cost",
            value=usd(eco.ceiling),
            kind="calculation",
            data_class="derived",
            source="Calculated",
            method=(
                f"The most one unit may cost to land and still leave {margin} after ads, "
                f"and for {whole(plan.first_order_units)} units to fit the capital. "
                "Worked out by the Profit Lab's engine."
            ),
            inputs=(*inputs, *plans, "plan.first_order_units", "plan.capital"),
        )
    )
    work.metric(
        "cost_headroom",
        eco.headroom,
        weakest,
        price.age,
        price.sources,
        f"{pct(eco.headroom)} of the price",
    )
    work.metric(
        "unit_profit",
        eco.unit_profit,
        weakest,
        price.age,
        price.sources,
        f"{usd(eco.unit_profit)} a unit",
    )
    work.cites["cost_headroom"] = (key, *inputs)
    work.cites["unit_profit"] = (key, *inputs)
    work.find(
        "ceiling",
        "profitability",
        f"To keep {margin} after ads at {usd(product.price)}, one unit may cost at most "
        f"{usd(eco.ceiling)} landed: product, packaging, freight and duty together. That is "
        f"{pct(eco.headroom)} of the price, and at that cost a unit earns "
        f"{usd(eco.unit_profit)}.",
        key,
        *inputs,
        *plans,
    )
    if eco.binding == "capital":
        work.find(
            "capital_limit",
            "profitability",
            f"Your capital sets that limit, not the margin: {whole(plan.first_order_units)} "
            f"units for {usd(plan.capital)} is {usd(eco.capital_ceiling)} a unit. The margin "
            f"alone would allow {usd(eco.margin_ceiling)}.",
            key,
            "plan.capital",
            "plan.first_order_units",
        )

    first = work.fact(
        Fact(
            key="calc.first_order",
            label="Cost of a first order",
            value=usd(eco.first_order_cost),
            kind="calculation",
            data_class="derived",
            source="Calculated",
            method=(
                f"{whole(plan.first_order_units)} units at the highest landed cost of "
                f"{usd(eco.ceiling)}."
            ),
            inputs=(key, "plan.first_order_units"),
        )
    )
    work.metric(
        "first_order_share",
        eco.first_order_share,
        weakest,
        price.age,
        price.sources,
        f"{pct(eco.first_order_share)} of your capital",
    )
    work.cites["first_order_share"] = (first, key, "plan.capital")
    work.find(
        "first_order",
        "capital",
        f"A first order of {whole(plan.first_order_units)} units at that cost is "
        f"{usd(eco.first_order_cost)}, {pct(eco.first_order_share)} of your "
        f"{usd(plan.capital)}.",
        first,
        "plan.capital",
        "plan.first_order_units",
    )

    if eco.assumed is not None and plan.landed_cost_share is not None:
        guess = eco.assumed
        assumed = work.fact(
            Fact(
                key="calc.assumed_margin",
                label="Margin after ads at your guessed cost",
                value=pct(guess.margin_after_ads),
                kind="calculation",
                data_class="derived",
                source="Calculated",
                method=(
                    f"The same sums with a landed cost of {usd(guess.landed)}, your guess of "
                    f"{pct(plan.landed_cost_share)} of the price."
                ),
                inputs=(*inputs, *plans, "plan.landed_cost_share"),
            )
        )
        verdict = "meets" if guess.meets_target else "misses"
        work.find(
            "assumed",
            "profitability",
            f"At your guess of {pct(plan.landed_cost_share)} of the price "
            f"({usd(guess.landed)} landed), the margin after ads is "
            f"{pct(guess.margin_after_ads)}, which {verdict} your {margin}. The guess is "
            "yours; it does not change the score.",
            assumed,
            "plan.landed_cost_share",
        )
    return eco, None, chosen, found.fulfilment.size_tier_label, storage_included


def _competition(
    work: _Work, product: ProductOut, history: Sequence[SnapshotOut], peers: Peers | None
) -> None:
    reviews = _reading(
        work,
        product,
        history,
        "review_count",
        "" if product.review_count is None else whole(product.review_count),
    )
    if reviews is None:
        work.lever("competition", "No review count is known for this listing.")
        return
    work.metric(
        "reviews",
        reviews.value,
        reviews.data_class,
        reviews.age,
        reviews.sources,
        _count(int(reviews.value), "review", "reviews"),
    )
    work.cites["reviews"] = ("review_count",)
    text = f"The listing has {_count(int(reviews.value), 'review', 'reviews')}."
    cited = ["review_count"]

    revenue = work.facts.get("monthly_revenue")
    if revenue is not None and product.monthly_revenue is not None and reviews.value > 0:
        each = product.monthly_revenue / reviews.value
        key = work.fact(
            Fact(
                key="calc.revenue_per_review",
                label="Revenue a month for each review",
                value=usd(each),
                kind="calculation",
                data_class="derived",
                source="Calculated",
                method="Estimated revenue a month divided by the number of reviews.",
                inputs=("monthly_revenue", "review_count"),
            )
        )
        today = work.setting.today
        age = max(reviews.age, (today - (revenue.observed_on or today)).days)
        work.metric(
            "revenue_per_review",
            each,
            work.weakest(revenue.data_class, reviews.data_class),
            age,
            1,
            f"{usd(each)} a review",
        )
        work.cites["revenue_per_review"] = (key, "monthly_revenue", "review_count")
        text += f" It earns an estimated {usd(each)} a month for each of them."
        cited.append(key)
    else:
        work.lever(
            "competition",
            "A revenue estimate would show how much the listing earns for each review.",
        )
    work.find("reviews", "competition", text, *cited)

    if peers is not None and peers.top_brand_share is not None and peers.top_brand:
        key = work.fact(
            Fact(
                key="calc.top_brand_share",
                label="Largest brand's share of the category",
                value=f"{pct(peers.top_brand_share)} ({peers.top_brand})",
                kind="calculation",
                data_class="derived",
                source="Calculated from your catalog",
                method=(
                    f"The estimated revenue of {peers.top_brand} among the "
                    f"{_count(peers.with_revenue, 'product', 'products')} of {peers.category} in "
                    "your catalog that have a brand and a revenue estimate. It describes your "
                    "catalog, not the whole of Amazon."
                ),
            )
        )
        work.metric(
            "top_brand_share",
            peers.top_brand_share,
            "provider_estimate",
            peers.median_age_days,
            1,
            f"{pct(peers.top_brand_share)} held by {peers.top_brand}",
        )
        work.cites["top_brand_share"] = (key,)
        work.find(
            "brands",
            "competition",
            f"{peers.top_brand} takes {pct(peers.top_brand_share)} of the estimated revenue "
            f"of the {_count(peers.with_revenue, 'product', 'products')} of {peers.category} in "
            "your catalog.",
            key,
        )
    else:
        work.lever(
            "competition",
            f"With {PEERS_MIN} or more products of this category in your catalog, each with a "
            "brand and a revenue estimate, the largest brand's share can be measured.",
        )


def _differentiation(work: _Work, product: ProductOut, history: Sequence[SnapshotOut]) -> None:
    rating = _reading(
        work, product, history, "rating", "" if product.rating is None else plain(product.rating)
    )
    if rating is None:
        work.lever("differentiation", "No star rating is known for this listing.")
        return
    work.metric(
        "rating",
        rating.value,
        rating.data_class,
        rating.age,
        rating.sources,
        f"{plain(rating.value)} stars",
    )
    work.cites["rating"] = ("rating",)
    cited = ["rating"]
    text = f"Rated {plain(rating.value)} stars"
    if "review_count" in work.facts and product.review_count is not None:
        text += f" from {_count(product.review_count, 'review', 'reviews')}"
        cited.append("review_count")
    work.find("rating", "differentiation", text + ".", *cited)


def _stability(work: _Work, history: Sequence[SnapshotOut]) -> None:
    price = _swing(history, "price")
    if price is None:
        work.lever(
            "stability",
            f"{STEADY_MIN_READINGS} readings over at least {STEADY_MIN_DAYS} days would show "
            "how steady the price and the sales rank are. Load newer files, or refresh the "
            "product from Amazon, as time passes.",
        )
        return
    today = work.setting.today

    def record(name: str, metric: str, label: str, swing: Swing) -> str:
        key = work.fact(
            Fact(
                key=f"calc.{metric}",
                label=label,
                value=pct(swing.value),
                kind="calculation",
                data_class="derived",
                source="Calculated from your catalog's history",
                observed_on=swing.newest,
                method=(
                    f"The spread of {swing.readings} dated readings over {swing.days} days, "
                    "as a share of their average."
                ),
                inputs=(name,),
            )
        )
        work.metric(
            metric,
            swing.value,
            "observed" if swing.observed else "user_supplied",
            max(0, (today - swing.newest).days),
            1,
            f"{pct(swing.value)} around its average",
        )
        work.cites[metric] = (key,)
        return key

    cited = [record("price", "price_volatility", "How much the price moves", price)]
    text = (
        f"Over {price.readings} readings in {price.days} days the price moved "
        f"{pct(price.value)} around its average"
    )
    rank = _swing(history, "bsr")
    if rank is not None:
        cited.append(record("bsr", "rank_volatility", "How much the sales rank moves", rank))
        text += f", and the sales rank {pct(rank.value)}"
    work.find("steadiness", "stability", text + ".", *cited)


RULES_METHOD = (
    "Words in the product's name and category are compared with each rule's words. A match "
    "is a prompt to read the regulator's page. No match is not a clearance."
)
RULES_SOURCE = "Hunt Scout's rule set, written from regulators' own pages"


def _compliance(work: _Work, product: ProductOut) -> dict[str, Any]:
    """Compares the product's name and category with the rule set.

    A rule that matches is evidence, counts in the score and, for a regulated kind the mission
    has not allowed, keeps the result out of the order. Where the product points at something
    the rule set has no rule for, the count would be short, so it is not given at all.
    """
    setting = work.setting
    rule_set = setting.rules
    found = compliance.match(product.title, product.category, rule_set)
    total = len(rule_set.rules)
    set_key = work.fact(
        Fact(
            key="rule.set",
            label="Rule set",
            value=f"Version {rule_set.version}: {_count(total, 'rule', 'rules')}",
            kind="rule",
            data_class="platform_estimate",
            source=RULES_SOURCE,
            observed_on=rule_set.as_of,
            method=RULES_METHOD,
        )
    )
    cited = [set_key]
    matched: list[dict[str, Any]] = []
    for hit in found.rules:
        rule = hit.rule
        key = work.fact(
            Fact(
                key=f"rule.{rule.key}",
                label=rule.label,
                value=f'Matched by "{hit.word}" in its {hit.where}',
                kind="rule",
                data_class="platform_estimate",
                source=f"{rule.regulator}: {rule.source_title}",
                observed_on=rule.read_on,
                method=" ".join(rule.requires) or rule.note,
            )
        )
        cited.append(key)
        said = (
            f'Its {hit.where} contains "{hit.word}". {rule.label} {rule.gist} ({rule.regulator}).'
        )
        work.find(f"rule.{rule.key}", "compliance", said, key)
        allowed = rule.key in setting.allowed
        blocks = rule.gate and not allowed
        if blocks:
            work.gates.append(
                scoring.Gate(
                    f"regulated.{rule.key}",
                    "blocked",
                    f"{said} It is ranked only when the mission allows {rule.named}.",
                )
            )
        matched.append(
            {
                "key": rule.key,
                "label": rule.label,
                "named": rule.named,
                "regulator": rule.regulator,
                "source_title": rule.source_title,
                "source_url": rule.source_url,
                "read_on": rule.read_on.isoformat(),
                "applies_to": rule.applies_to,
                "requires": list(rule.requires),
                "note": rule.note,
                "gate": rule.gate,
                "allowed": allowed,
                "blocks": blocks,
                "word": hit.word,
                "where": hit.where,
                "evidence": key,
            }
        )
    gaps: list[dict[str, Any]] = []
    for missed in found.gaps:
        gap = missed.gap
        key = work.fact(
            Fact(
                key=f"gap.{gap.key}",
                label=gap.label,
                value=f'No rule. Its {missed.where} contains "{missed.word}"',
                kind="rule",
                data_class="platform_estimate",
                source=RULES_SOURCE,
                observed_on=rule_set.as_of,
                method=gap.text,
            )
        )
        work.find(
            f"gap.{gap.key}",
            "compliance",
            f'Its {missed.where} contains "{missed.word}". {gap.text}',
            key,
        )
        work.lever(
            "compliance",
            f"There is no rule here for {gap.named}. Until one is written from the regulator's "
            "own page, this part of the score stays unknown for this product.",
        )
        gaps.append(
            {
                "key": gap.key,
                "label": gap.label,
                "named": gap.named,
                "text": gap.text,
                "word": missed.word,
                "where": missed.where,
                "evidence": key,
            }
        )
    if not gaps:
        count = len(matched)
        work.metric(
            "compliance_burden",
            D(count),
            "platform_estimate",
            None,
            1,
            "No rule matched" if count == 0 else _count(count, "rule", "rules"),
        )
        work.cites["compliance_burden"] = tuple(cited)
        if count == 0:
            work.find(
                "rules_none",
                "compliance",
                f"None of the {total} rules matched this product's name or category. That is "
                "not a clearance: the rule set holds only what could be read from regulators' "
                "pages.",
                set_key,
            )
    if matched:
        work.lever(
            "compliance",
            "Read the pages the rules come from. What they ask for costs money and time that "
            "are not in the sums here.",
        )
    return {
        "rule_set": rule_set.version,
        "as_of": rule_set.as_of.isoformat(),
        "rules_checked": total,
        "matched": matched,
        "gaps": gaps,
        "standing": [
            {"key": gap.key, "label": gap.label, "named": gap.named, "text": gap.text}
            for gap in rule_set.standing
        ],
    }


MONTH_NAMES = (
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


def _unfinished(left_out: tuple[str, int] | None) -> str:
    """Says which newest month was not counted, so the reader can see why it is missing."""
    if left_out is None:
        return ""
    month, views = left_out
    number = month[5:7]
    named = (
        f"{MONTH_NAMES[int(number) - 1]} {month[:4]}"
        if number.isdigit() and 1 <= int(number) <= 12
        else month
    )
    return (
        f" {named} is not among them: the source had counted only {views} "
        f"{'view' if views == 1 else 'views'} for it when it was read."
    )


def _interest(work: _Work, product: ProductOut) -> dict[str, Any] | None:
    """Page views of the article named as this kind of thing is: when people look it up."""
    words = kind.words_for(product.title, product.brand)
    if words is None:
        return None
    if not kind.names_an_article(words):
        work.lever(
            "demand",
            f'One word ("{words}") is too little to choose a Wikipedia article by, so public '
            "interest was not read. Product checks reads the article you choose.",
        )
        return None
    seen = work.setting.interest.get(words)
    if seen is None:
        work.lever(
            "demand",
            f'Public interest in "{words}" was not read in this run. A standard or deep '
            "mission reads it once the page-views source has answered a check under Data "
            "sources.",
        )
        return None
    if seen.article is None or not seen.months:
        work.lever(
            "demand",
            f'No English Wikipedia article is named exactly "{words}", so interest over time '
            "could not be read. Product checks searches with words of your own.",
        )
        return {"words": words, "article": None}
    named = f'the English Wikipedia article "{seen.article}"'
    article_key = work.fact(
        Fact(
            key="interest.article",
            label="Article read for public interest",
            value=seen.article,
            kind="calculation",
            data_class="platform_estimate",
            source="Worked out from the product's name",
            observed_on=work.setting.today,
            method=(
                "The English Wikipedia article whose title is exactly the words worked out "
                "from the product's name. " + kind.METHOD
            ),
        )
    )
    views = [count for _, count in seen.months]
    last = views[-12:]
    typical = sum(last) // len(last)
    views_key = work.fact(
        Fact(
            key="interest.views",
            label="Page views a month, last twelve months",
            value=whole(typical),
            kind="lookup",
            data_class="observed",
            source=seen.source,
            observed_on=seen.retrieved_on,
            method=(
                f"The average of the last {len(last)} complete months of views by people of "
                f"{named}." + _unfinished(seen.left_out)
            ),
            inputs=(article_key,),
        )
    )
    if seen.peak_months:
        month = seen.peak_months[0]
        index = dict(seen.seasonality)[month]
        peak_key = work.fact(
            Fact(
                key="interest.peak",
                label="Busiest months for page views",
                value=", ".join(
                    f"{MONTH_NAMES[busy - 1]} at {dict(seen.seasonality)[busy]}"
                    for busy in seen.peak_months
                )
                + " times a typical month",
                kind="calculation",
                data_class="observed",
                source=seen.source,
                observed_on=seen.retrieved_on,
                method=(
                    "The average views in each calendar month over three years, divided by the "
                    "average of all months. A month counts as busy from 1.15."
                ),
                inputs=(views_key,),
            )
        )
        work.find(
            "interest_season",
            "demand",
            f"Page views of {named} are highest in {MONTH_NAMES[month - 1]}, at {index} times a "
            "typical month. That is when people look the thing up, which is not the same as "
            "when it sells on Amazon.",
            peak_key,
            article_key,
        )
    elif seen.seasonality:
        work.find(
            "interest_steady",
            "demand",
            f"Page views of {named} show no month that stands 15% above a typical month over "
            "three years. That is a sign of steady interest, not a measure of sales.",
            views_key,
            article_key,
        )
    change: Decimal | None = None
    before = sum(views[-24:-12])
    if len(views) >= 24 and before > 0:
        change = D(sum(last)) / D(before) - 1
        direction = "higher" if change > 0 else "lower"
        said = (
            "about the same as"
            if abs(change) < D("0.005")
            else f"{pct(abs(change))} {direction} than"
        )
        change_key = work.fact(
            Fact(
                key="interest.change",
                label="Page views, last twelve months against the twelve before",
                value=("+" if change > 0 else "") + pct(change),
                kind="calculation",
                data_class="observed",
                source=seen.source,
                observed_on=seen.retrieved_on,
                method="Views in the last twelve complete months over views in the twelve before.",
                inputs=(views_key,),
            )
        )
        work.find(
            "interest_change",
            "demand",
            f"Views of {named} in the last twelve months were {said} in the twelve months before.",
            change_key,
            article_key,
        )
    work.lever(
        "demand",
        "Page views show interest, not sales, and the article is a guess from the product's "
        "name. Product checks draws the three years and lets you choose another article.",
    )
    return {
        "words": words,
        "article": seen.article,
        "url": seen.url,
        "source": seen.source,
        "retrieved_on": None if seen.retrieved_on is None else seen.retrieved_on.isoformat(),
        "months": [{"month": month, "views": count} for month, count in seen.months],
        "seasonality": [{"month": month, "index": index} for month, index in seen.seasonality],
        "peak_months": list(seen.peak_months),
        "typical_views": typical,
        "left_out": (
            None
            if seen.left_out is None
            else {"month": seen.left_out[0], "views": seen.left_out[1]}
        ),
        "change": None if change is None else str(change.quantize(D("0.0001"))),
        "evidence": views_key,
    }


RECALLS_BY = "U.S. Consumer Product Safety Commission"


def _recalls(work: _Work, product: ProductOut) -> dict[str, Any] | None:
    """Recalls of things of this name: a count from the public record, if it was searched."""
    words = kind.words_for(product.title, product.brand)
    if words is None:
        work.lever(
            "compliance",
            "The product's name gives no words to search the published recalls with. "
            "Product checks searches them with words of your own.",
        )
        return None
    found = work.setting.recalls.get(words)
    if found is None:
        work.lever(
            "compliance",
            f'Recalls of products named "{words}" were not looked up in this run. A standard '
            "or deep mission looks them up once the recalls source has answered a check under "
            "Data sources. Product checks does it for any words.",
        )
        return None
    since = found.since.isoformat()
    number = ("at least " if found.capped else "") + _count(found.count, "recall", "recalls")
    shown = "None found" if found.count == 0 else number[0].upper() + number[1:]
    words_key = work.fact(
        Fact(
            key="recalls.words",
            label="Words searched for recalls",
            value=words,
            kind="calculation",
            data_class="platform_estimate",
            source="Worked out from the product's name",
            observed_on=work.setting.today,
            method=kind.METHOD,
        )
    )
    count_key = work.fact(
        Fact(
            key="recalls.count",
            label=f"Recalls dated {since} or later",
            value=shown,
            kind="lookup",
            data_class="observed",
            source=found.source,
            observed_on=found.retrieved_on,
            method=(
                f'Recalls published by the {RECALLS_BY} that name "{words}" as whole words, '
                f"in a product or in the title, dated {since} or later. The source is asked "
                "for names that contain the words, and what it returns is checked."
            ),
            inputs=(words_key,),
        )
    )
    # The count is the commission's; that these words name this product is our guess.
    work.metric(
        "recalls",
        D(found.count),
        work.weakest("observed", "platform_estimate"),
        max(0, (work.setting.today - found.retrieved_on).days),
        1,
        shown,
    )
    work.cites["recalls"] = (count_key, words_key)
    if found.count == 0:
        work.find(
            "recalls_none",
            "compliance",
            f'A search of the recalls published by the {RECALLS_BY} for "{words}" found '
            f"none dated {since} or later. The words were worked out from the product's name, "
            "and other words for the same thing may find some.",
            count_key,
            words_key,
        )
    else:
        one = found.count == 1 and not found.capped
        work.find(
            "recalls_found",
            "compliance",
            f"The {RECALLS_BY} has published {number} that {'names' if one else 'name'} "
            f'"{words}", dated {since} or later. {"It is" if one else "They are"} of particular '
            f"products, not of this one, and {'shows' if one else 'show'} what has gone wrong "
            "with things of this kind.",
            count_key,
            words_key,
        )
    work.lever(
        "compliance",
        "Check the words that were searched for recalls. Product checks searches the recalls "
        "with words of your own and shows each one.",
    )
    return {
        "words": words,
        "since": since,
        "count": found.count,
        "capped": found.capped,
        "retrieved_on": found.retrieved_on.isoformat(),
        "source": found.source,
        "url": found.url,
        "latest": [dict(item) for item in found.latest],
        "evidence": count_key,
    }


def analyse(
    product: ProductOut,
    history: Sequence[SnapshotOut],
    peers: Peers | None,
    book: FeeSource,
    setting: Setting,
) -> Analysed:
    """Everything that can be said about one product from what the workspace holds."""
    work = _Work(setting)
    _plan_facts(work)
    price = _reading(
        work, product, history, "price", "" if product.price is None else usd(product.price)
    )
    for name in ("bsr", "seller_count"):
        value = getattr(product, name)
        _reading(work, product, history, name, "" if value is None else whole(value))

    _demand(work, product, history)
    eco, unavailable, chosen, size_tier, storage_included = _economics(work, product, book, price)
    if unavailable is not None:
        work.lever("capital", "The cost of a first order follows from the cost limit above.")
    _competition(work, product, history, peers)
    _differentiation(work, product, history)
    work.lever(
        "sourcing",
        "A supplier's quote would show whether the cost limit can be met. Quotes arrive with "
        "the Supplier Hub, which is not built yet.",
    )
    _stability(work, history)
    checked = _compliance(work, product)
    recalled = _recalls(work, product)
    interested = _interest(work, product)
    if work.draft_fees:
        work.lever(
            "profitability",
            "The fee tables are drafts. Confirm them against Amazon's pages under Reference "
            "data, and the fees count as observed instead of assumed.",
        )

    result = scoring.score(setting.profile, work.metrics, work.gates, setting.risk_tolerance)
    package = _package(product)
    figures: dict[str, Any] = {
        "price": None if product.price is None else str(product.price),
        "rating": None if product.rating is None else plain(product.rating),
        "review_count": product.review_count,
        "bsr": product.bsr,
        "monthly_sales": product.monthly_sales,
        "monthly_revenue": (
            None if product.monthly_revenue is None else str(product.monthly_revenue)
        ),
        "seller_count": product.seller_count,
        "observed_on": None if product.observed_on is None else product.observed_on.isoformat(),
        "package": (
            None
            if package is None
            else {
                "length_in": plain(package.length_in),
                "width_in": plain(package.width_in),
                "height_in": plain(package.height_in),
                "weight_lb": plain(package.weight_lb),
            }
        ),
    }
    return Analysed(
        asin=product.asin,
        title=product.title,
        brand=product.brand,
        category=product.category,
        result=result,
        economics=eco,
        economics_unavailable=unavailable,
        fee_category=chosen,
        size_tier=size_tier,
        oversize=work.oversize,
        storage_included=storage_included,
        draft_fees=tuple(work.draft_fees),
        peers=peers,
        facts=tuple(work.facts.values()),
        findings=tuple(work.findings),
        levers=tuple(work.levers),
        cites=work.cites,
        shown=work.shown,
        figures=figures,
        compliance=checked,
        recalls=recalled,
        interest=interested,
    )
