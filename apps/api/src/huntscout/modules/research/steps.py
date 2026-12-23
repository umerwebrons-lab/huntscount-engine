"""The work a run can do, one handler for each kind of step.

A handler reads and writes through the other modules' services, inside the transaction the
engine gives it. It returns what it found; the engine records the outcome.
"""

from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from huntscout.core.config import Settings
from huntscout.core.errors import AppError
from huntscout.modules.catalog import service as catalog
from huntscout.modules.compliance import rules as compliance
from huntscout.modules.identity.deps import OrgActor
from huntscout.modules.profitlab import reference
from huntscout.modules.providers import service as sources
from huntscout.modules.research import analysis, economics, kind, opportunities, screen
from huntscout.modules.research.models import Mission, Run, Step
from huntscout.modules.research.schema import DEPTHS, Constraints, DepthPlan
from huntscout.modules.scoring.profile import PROFILE_V1

AMAZON = "amazon_sp_api"
# The most products one run looks at.
CATALOG_LIMIT = 5000
# The most products listed in a step's result.
LISTED = 200


class Fail(Exception):
    """The step cannot succeed, now or on a retry. The message is shown to the user."""

    def __init__(self, reason: str, *, refused: bool = False) -> None:
        super().__init__(reason)
        # True when a data source turned our credentials or permissions down.
        self.refused = refused


class Retry(Exception):
    """The step failed in a way that may pass. The message is shown to the user."""


class Wait(Exception):
    """A data source asked us to slow down. The run waits; no attempt is used up."""

    def __init__(self, reason: str, seconds: int = 60) -> None:
        super().__init__(reason)
        self.seconds = seconds


@dataclass
class Context:
    actor: OrgActor
    settings: Settings
    mission: Mission
    run: Run
    step: Step
    # Every step of the run so far, in order.
    steps: list[Step]
    constraints: Constraints
    today: date

    @property
    def depth(self) -> DepthPlan:
        return DEPTHS[self.mission.depth]


@dataclass(frozen=True)
class Handler:
    run: Callable[[Context], dict[str, Any]]
    # The most real calls to data sources one execution makes.
    calls: int = 0
    # How long a result may be reused by a later attempt. None: always done again.
    fresh_for: timedelta | None = None

    def estimate(self) -> dict[str, int]:
        return {"provider_calls": self.calls}


def result(
    summary: str,
    *,
    facts: Iterable[tuple[str, str]] = (),
    notes: Iterable[str] = (),
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "summary": summary,
        "facts": [{"label": label, "value": value} for label, value in facts],
        "notes": list(notes),
        "data": data or {},
    }


def _count(number: int, one: str, many: str) -> str:
    return f"{number} {one if number == 1 else many}"


# --- plan --------------------------------------------------------------------------------


def survey(
    actor: OrgActor, mission_depth: str, constraints: Constraints, budget_calls: int
) -> dict[str, Any]:
    """What this workspace can research now. Shared by the plan step and the estimate."""
    depth = DEPTHS[mission_depth]
    stats = catalog.stats(actor)
    amazon = sources.get_provider(actor, AMAZON)
    wanted = budget_calls > 0 and (depth.read_items > 0 or depth.add_items > 0)
    usable = amazon.has_credential and amazon.state != "failing"
    notes: list[str] = []
    if wanted and not amazon.has_credential:
        notes.append(
            "Your Amazon account is not connected, so figures are not read again and no new "
            "items are searched for. The run uses what is in your catalog."
        )
    elif wanted and not usable:
        notes.append(
            "The last call to Amazon failed, so it is not used in this run. "
            "Check it under Data sources."
        )
    elif constraints.keywords and not wanted:
        notes.append(
            "Search words are used only at standard or deep depth, with calls to data "
            "sources allowed."
        )
    tables = [what for what in reference.FeeBook(actor).missing if what != "storage fee"]
    if constraints.fulfilment != "FBA":
        notes.append(
            "Fees are worked out for Fulfilment by Amazon only. With your own shipping, "
            "products are screened but not ranked."
        )
    elif tables:
        notes.append(
            f"No {' or '.join(tables)} table is in force, so products can be screened but not "
            "ranked. Import the fee tables under Reference data."
        )
    recalls = sources.get_provider(actor, sources.RECALLS)
    recalls_wanted = budget_calls > 0 and depth.recall_searches > 0
    look_up = recalls_wanted and recalls.state == "verified_live"
    if recalls_wanted and recalls.state == "failing":
        notes.append(
            "The last call to the recalls source failed, so recalls are not looked up in "
            "this run. Check it under Data sources."
        )
    elif recalls_wanted and not look_up:
        notes.append(
            "Recalls are not looked up: the recalls source has not answered a check in this "
            "workspace yet. Check it under Data sources, then start a mission again."
        )
    views = sources.get_provider(actor, sources.INTEREST)
    interest_wanted = budget_calls > 0 and depth.interest_lookups > 0
    read_interest = interest_wanted and views.state == "verified_live"
    if interest_wanted and views.state == "failing":
        notes.append(
            "The last call to the page-views source failed, so public interest is not read in "
            "this run. Check it under Data sources."
        )
    elif interest_wanted and not read_interest:
        notes.append(
            "Public interest is not read: the page-views source has not answered a check in "
            "this workspace yet. Check it under Data sources, then start a mission again."
        )
    can = wanted and usable
    words = list(constraints.keywords) if can and depth.add_items else []
    account = "Not connected" if not amazon.has_credential else "Connected" if usable else "Failing"
    return {
        "catalog": stats.model_dump(mode="json"),
        "amazon": account,
        "search_words": words,
        "read_amazon": bool(can and depth.read_items),
        "recalls": look_up,
        "interest": read_interest,
        "fee_tables_missing": tables,
        "notes": notes,
        "strategies": [
            {
                "key": "catalog_screen",
                "name": "Screen your catalog against the constraints",
                "used": stats.total > 0 or bool(words),
                "why": f"{_count(stats.total, 'product', 'products')} in the catalog.",
            },
            {
                "key": "amazon_search",
                "name": "Search Amazon's catalog for new items",
                "used": bool(words),
                "why": (
                    f"{_count(len(words), 'search', 'searches')} planned."
                    if words
                    else "Needs search words, a connected Amazon account and calls allowed."
                ),
            },
            {
                "key": "amazon_read",
                "name": "Read current figures from Amazon",
                "used": bool(can and depth.read_items),
                "why": (
                    f"Up to {depth.read_items} products with old or incomplete figures."
                    if can and depth.read_items
                    else "Needs a connected Amazon account, standard or deep depth and calls "
                    "allowed."
                ),
            },
            {
                "key": "recall_search",
                "name": "Look up recalls of the kinds of product that fit",
                "used": look_up,
                "why": (
                    f"Up to {depth.recall_searches} kinds of product, in the recalls the "
                    "Consumer Product Safety Commission has published."
                    if look_up
                    else "Needs standard or deep depth, calls allowed and a recalls source "
                    "that has answered a check."
                ),
            },
            {
                "key": "interest_lookup",
                "name": "Read public interest in the kinds of product that fit",
                "used": read_interest,
                "why": (
                    f"Up to {depth.interest_lookups} kinds of product: three years of page views "
                    "of the English Wikipedia article of that name."
                    if read_interest
                    else "Needs standard or deep depth, calls allowed and a page-views source "
                    "that has answered a check."
                ),
            },
        ],
    }


EMPTY = (
    "Your catalog has no products. Import a file or add products under Product Explorer, "
    "then start the mission again."
)


def _plan(ctx: Context) -> dict[str, Any]:
    found = survey(
        ctx.actor, ctx.mission.depth, ctx.constraints, int(ctx.run.budget["provider_calls"])
    )
    stats = found["catalog"]
    if stats["total"] == 0 and not found["search_words"]:
        raise Fail(EMPTY)
    return result(
        f"{_count(stats['total'], 'product', 'products')} in the catalog, "
        f"{stats['priced']} with a price. Amazon account: {found['amazon'].lower()}.",
        facts=[
            ("Products in the catalog", str(stats["total"])),
            ("With a price", str(stats["priced"])),
            ("With size and weight", str(stats["measured"])),
            ("Newest reading", stats["newest"] or "None"),
            ("Amazon account", found["amazon"]),
        ],
        notes=found["notes"],
        data=found,
    )


# --- Amazon, through the workspace's own account -------------------------------------------


def _amazon_search(ctx: Context) -> dict[str, Any]:
    words = str(ctx.step.input["words"])
    found = catalog.amazon_search(ctx.actor, ctx.settings, words)
    new = [item.asin for item in found.items if not item.in_catalog]
    return result(
        f'"{words}": {_count(len(found.items), "item", "items")} read, '
        f"{len(new)} not yet in your catalog.",
        data={"words": words, "total": found.total, "read": len(found.items), "new_asins": new},
    )


def _amazon_item(ctx: Context) -> dict[str, Any]:
    asin = str(ctx.step.input["asin"])
    created = not catalog.by_asins(ctx.actor, [asin])
    if created:
        catalog.create_product(ctx.actor, catalog.ProductIn(asin=asin))
    read = catalog.refresh_from_amazon(ctx.actor, ctx.settings, asin)
    ending = " and added to your catalog." if created else "."
    return result(
        f"{asin}: read from Amazon{ending}",
        notes=read.notes,
        data={"asin": asin, "created": created},
    )


# --- screen ------------------------------------------------------------------------------


def items(products: Iterable[catalog.ProductOut]) -> list[screen.Item]:
    return [
        screen.Item(
            asin=p.asin,
            title=p.title,
            category=p.category,
            price=p.price,
            observed_on=p.observed_on,
            measured=None not in (p.weight_lb, p.length_in, p.width_in, p.height_in),
        )
        for p in products
    ]


def recall_words(products: Iterable[catalog.ProductOut]) -> list[str]:
    """The kinds of product to look up, each once: the kind most products share first."""
    words = [kind.words_for(p.title, p.brand) for p in products]
    counted = Counter(w for w in words if w is not None)
    return sorted(counted, key=lambda w: (-counted[w], w))


def _near(found: screen.Near | None) -> dict[str, Any] | None:
    if found is None:
        return None
    return {
        "count": found.count,
        "price_min": None if found.price_min is None else str(found.price_min),
        "price_max": None if found.price_max is None else str(found.price_max),
    }


def _screen(ctx: Context) -> dict[str, Any]:
    products = catalog.everything(ctx.actor, CATALOG_LIMIT + 1)
    notes = []
    if len(products) > CATALOG_LIMIT:
        products = products[:CATALOG_LIMIT]
        notes.append(f"Only the first {CATALOG_LIMIT} products of the catalog were looked at.")
    found = screen.screen(items(products), ctx.constraints)
    passed = sorted(found.passed, key=lambda item: (item.title.casefold(), item.asin))
    fitting = {item.asin for item in passed}
    kinds = recall_words(p for p in products if p.asin in fitting)
    return result(
        f"{len(passed)} of {_count(len(products), 'product', 'products')} fit your "
        "categories and price band.",
        facts=[(screen.REASONS[name], str(count)) for name, count in found.rejected.items()],
        notes=notes,
        data={
            "total": len(products),
            "passed": len(passed),
            "rejected": found.rejected,
            "asins": [item.asin for item in passed],
            "candidates": [
                {
                    "asin": item.asin,
                    "title": item.title,
                    "category": item.category,
                    "price": None if item.price is None else str(item.price),
                }
                for item in passed[:LISTED]
            ],
            "near": _near(found.near),
            "to_read": screen.reading_order(passed, ctx.today),
            "recall_words": kinds,
            "interest_words": [words for words in kinds if kind.names_an_article(words)],
        },
    )


# --- recalls -----------------------------------------------------------------------------

# Recalls dated this many years back are counted.
RECALL_YEARS = 5
# This many of the newest recalls are kept with the result, to be shown.
RECALLS_SHOWN = 3


def years_back(day: date, years: int) -> date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:  # 29 February
        return day.replace(year=day.year - years, day=28)


def _recall_search(ctx: Context) -> dict[str, Any]:
    words = str(ctx.step.input["words"])
    found, source = sources.recall_search(ctx.actor, words)
    since = years_back(ctx.today, RECALL_YEARS)
    # The source looks for the words anywhere in a name, so "lamp" brings back "clamp".
    # Only recalls that name the thing as whole words, in a product or the title, count.
    naming = [r for r in found.recalls if kind.named_in(words, " | ".join([r.title, *r.products]))]
    recent = [r for r in naming if r.date is not None and r.date >= since]
    # The source's answer is cut to its newest recalls. When every one that is listed is
    # recent, there may be more that are recent and not listed.
    listed = [r.date for r in found.recalls if r.date is not None]
    capped = found.total > len(found.recalls) and all(day >= since for day in listed)
    more = "at least " if capped else ""
    return result(
        f'"{words}": {more}{_count(len(recent), "recall", "recalls")} dated '
        f"{since.isoformat()} or later.",
        facts=[
            ("Returned by the source", str(found.total)),
            ("Naming the thing as whole words", str(len(naming))),
            (f"Dated {since.isoformat()} or later", str(len(recent))),
        ],
        data={
            "words": words,
            "since": since.isoformat(),
            "count": len(recent),
            "capped": capped,
            "all_years": found.total,
            "retrieved_on": source.retrieved_at.date().isoformat(),
            "source": source.name,
            "url": source.url,
            "latest": [
                {
                    "number": r.number,
                    "date": None if r.date is None else r.date.isoformat(),
                    "title": r.title[:160],
                    "url": r.url,
                }
                for r in recent[:RECALLS_SHOWN]
            ],
        },
    )


def recalls_found(steps: Sequence[Step]) -> dict[str, analysis.RecallCount]:
    """What the recall searches of a run found, by the words searched."""
    found: dict[str, analysis.RecallCount] = {}
    for step in steps:
        if step.kind != "recall_search" or step.status != "succeeded":
            continue
        data = (step.output or {})["data"]
        found[str(data["words"])] = analysis.RecallCount(
            words=str(data["words"]),
            since=date.fromisoformat(data["since"]),
            count=int(data["count"]),
            capped=bool(data["capped"]),
            retrieved_on=date.fromisoformat(data["retrieved_on"]),
            source=str(data["source"]),
            url=str(data["url"]),
            latest=tuple(dict(item) for item in data["latest"]),
        )
    return found


# --- public interest ---------------------------------------------------------------------


def _interest_lookup(ctx: Context) -> dict[str, Any]:
    words = str(ctx.step.input["words"])
    titles, _ = sources.interest_titles(ctx.actor, ctx.settings, words)
    article = kind.article_for(words, titles.titles)
    nothing = result(
        f'"{words}": no English Wikipedia article has exactly that name.',
        data={"words": words, "article": None},
    )
    if article is None:
        return nothing
    try:
        seen, source = sources.interest_views(ctx.actor, ctx.settings, article)
    except AppError as exc:
        # An article nobody has viewed is the same as no article: a gap, not a failure.
        if exc.code == "not_found_at_source":
            return nothing
        raise
    return result(
        f'"{words}": {_count(len(seen.months), "month", "months")} of page views of the '
        f'article "{seen.article}".',
        data={
            "words": words,
            "article": seen.article,
            "url": source.url,
            "source": source.name,
            "retrieved_on": source.retrieved_at.date().isoformat(),
            "months": [month.model_dump() for month in seen.months],
            "seasonality": [season.model_dump() for season in seen.seasonality],
            "peak_months": list(seen.peak_months),
            "left_out": None if seen.left_out is None else seen.left_out.model_dump(),
        },
    )


def _left_out(month: object) -> tuple[str, int] | None:
    if not isinstance(month, dict):
        return None
    return str(month["month"]), int(month["views"])


def interest_found(steps: Sequence[Step]) -> dict[str, analysis.InterestSeen]:
    """What the run read about public interest, by the words searched."""
    found: dict[str, analysis.InterestSeen] = {}
    for step in steps:
        if step.kind != "interest_lookup" or step.status != "succeeded":
            continue
        data = (step.output or {})["data"]
        words = str(data["words"])
        if data.get("article") is None:
            found[words] = analysis.InterestSeen(words=words, article=None)
            continue
        found[words] = analysis.InterestSeen(
            words=words,
            article=str(data["article"]),
            url=str(data["url"]),
            source=str(data["source"]),
            retrieved_on=date.fromisoformat(data["retrieved_on"]),
            months=tuple((str(m["month"]), int(m["views"])) for m in data["months"]),
            seasonality=tuple((int(s["month"]), str(s["index"])) for s in data["seasonality"]),
            peak_months=tuple(int(month) for month in data["peak_months"]),
            left_out=_left_out(data.get("left_out")),
        )
    return found


# --- analyse and challenge ---------------------------------------------------------------

UNCALIBRATED = (
    "Scores use the profile {version}. Its weights and curves are judgement: they have not "
    "been checked against what products went on to earn."
)


def setting_of(
    constraints: Constraints,
    today: date,
    recalls: dict[str, analysis.RecallCount] | None = None,
    interest: dict[str, analysis.InterestSeen] | None = None,
) -> analysis.Setting:
    """The planning figures of a mission, with defaults where it set none."""
    defaults: set[str] = set()
    ads = constraints.ads_share
    if ads is None:
        ads = economics.DEFAULT_ADS_SHARE
        defaults.add("ads_share")
    returns = constraints.return_rate
    if returns is None:
        returns = economics.DEFAULT_RETURN_RATE
        defaults.add("return_rate")
    units = constraints.first_order_units
    if units is None:
        units = economics.DEFAULT_FIRST_ORDER_UNITS
        defaults.add("first_order_units")
    return analysis.Setting(
        today=today,
        plan=economics.Plan(
            capital=constraints.capital_usd,
            target_margin=constraints.target_margin_after_ads,
            ads_share=ads,
            return_rate=returns,
            first_order_units=units,
            landed_cost_share=constraints.landed_cost_share,
        ),
        defaults=frozenset(defaults),
        risk_tolerance=constraints.risk_tolerance,
        fulfilment=constraints.fulfilment,
        profile=PROFILE_V1,
        rules=compliance.CURRENT,
        allowed=frozenset(constraints.allow_regulated),
        recalls=recalls or {},
        interest=interest or {},
    )


def default_notes(setting: analysis.Setting) -> list[str]:
    plan = setting.plan
    words = {
        "ads_share": f"advertising at {analysis.pct(plan.ads_share)} of sales",
        "return_rate": f"{analysis.pct(plan.return_rate)} of units returned",
        "first_order_units": f"a first order of {analysis.whole(plan.first_order_units)} units",
    }
    used = [
        words[name]
        for name in ("ads_share", "return_rate", "first_order_units")
        if name in setting.defaults
    ]
    if not used:
        return []
    return ["Defaults were used because the mission did not set its own: " + ", ".join(used) + "."]


def analyse_products(
    actor: OrgActor,
    asins: list[str],
    constraints: Constraints,
    today: date,
    recalls: dict[str, analysis.RecallCount] | None = None,
    interest: dict[str, analysis.InterestSeen] | None = None,
) -> tuple[list[analysis.Analysed], analysis.Setting, list[str]]:
    """Scores the products with these ASINs that still fit. Shared with the estimate."""
    everything = catalog.everything(actor, CATALOG_LIMIT)
    found = catalog.by_asins(actor, asins)
    fitting = {item.asin for item in screen.screen(items(found), constraints).passed}
    products = [p for p in found if p.asin in fitting]
    histories = catalog.histories(
        actor, [p.asin for p in products], today - timedelta(days=analysis.HISTORY_DAYS)
    )
    book = reference.FeeBook(actor, today)
    setting = setting_of(constraints, today, recalls, interest)
    peers = analysis.peers_by_category(everything, today)
    analysed = [
        analysis.analyse(
            p, histories.get(p.asin, ()), peers.get(p.category.strip().casefold()), book, setting
        )
        for p in products
    ]
    missing = [what for what in book.missing if what != "storage fee"]
    return analysed, setting, missing


def _analyse(ctx: Context) -> dict[str, Any]:
    screened = next(
        (s for s in reversed(ctx.steps) if s.kind == "screen" and s.status == "succeeded"), None
    )
    if screened is None:
        raise Fail("There is no screening to work from.")
    asins = list((screened.output or {})["data"]["asins"])
    looked_up = recalls_found(ctx.steps)
    analysed, setting, missing = analyse_products(
        ctx.actor, asins, ctx.constraints, ctx.today, looked_up, interest_found(ctx.steps)
    )
    kept, ranks, counts = opportunities.keep(analysed)
    opportunities.store(ctx.actor.session, ctx.actor.org_id, ctx.run.id, kept, ranks, setting)

    notes: list[str] = []
    if ctx.constraints.fulfilment != "FBA":
        notes.append(
            "Fees are worked out for Fulfilment by Amazon only, so nothing could be ranked."
        )
    elif missing:
        notes.append(
            f"No {' or '.join(missing)} table is in force, so nothing could be ranked. Import "
            "the fee tables under Reference data."
        )
    # Notes that belong in the run's result as well as on this step.
    carry = default_notes(setting)
    regulated = opportunities.blocked_kinds(analysed)
    if regulated:
        kinds = ", ".join(f"{kind['label']} ({kind['count']})" for kind in regulated)
        carry.append(
            f"{_count(counts['blocked'], 'product is', 'products are')} blocked, being of a "
            f"regulated kind the mission does not allow: {kinds}."
        )
    if len(kept) < len(analysed):
        carry.append(
            f"Only the best {opportunities.KEEP_RANKED} ranked results and "
            f"{opportunities.KEEP_OTHER} of the others are kept."
        )
    if analysed:
        carry.append(UNCALIBRATED.format(version=PROFILE_V1.version))
    notes.extend(carry)
    ranked = counts["ranked"]
    summary = (
        f"{ranked} of {_count(len(analysed), 'product', 'products')} ranked."
        if analysed
        else "No product fits, so there was nothing to score."
    )
    return result(
        summary,
        facts=[
            ("Ranked", str(ranked)),
            ("Need more evidence", str(counts["insufficient_evidence"])),
            ("Left out by a gate", str(counts["excluded"])),
            ("Blocked", str(counts["blocked"])),
        ],
        notes=notes,
        data={
            "analysed": len(analysed),
            "kept": len(kept),
            "counts": counts,
            "profile": PROFILE_V1.version,
            "defaults": sorted(setting.defaults),
            "fee_tables_missing": missing,
            "blocked_kinds": regulated,
            "rule_set": setting.rules.version,
            "recall_searches": len(looked_up),
            "carry": carry,
        },
    )


def _challenge(ctx: Context) -> dict[str, Any]:
    tally = opportunities.challenge_all(ctx.actor.session, ctx.actor.org_id, ctx.run.id, ctx.today)
    ranked = tally["holds"] + tally["weak"]
    if tally["challenged"] == 0:
        summary = "There was nothing to challenge."
    elif ranked == 0:
        summary = f"{_count(tally['doubts'], 'doubt', 'doubts')} recorded. Nothing is ranked."
    else:
        summary = (
            f"{_count(tally['doubts'], 'doubt', 'doubts')} recorded. {tally['weak']} of "
            f"{_count(ranked, 'ranked result', 'ranked results')} marked as resting on "
            "thin evidence."
        )
    notes = []
    if tally["dropped"]:
        notes.append(
            f"{_count(tally['dropped'], 'finding was', 'findings were')} removed for citing "
            "evidence that is not there."
        )
    return result(
        summary,
        facts=[
            ("Results challenged", str(tally["challenged"])),
            ("Hold up", str(tally["holds"])),
            ("Thin evidence", str(tally["weak"])),
            ("Doubts recorded", str(tally["doubts"])),
            ("Citations checked", str(tally["cited"])),
        ],
        notes=notes,
        data=tally,
    )


# --- wrap up -----------------------------------------------------------------------------


def _text(value: object) -> str | None:
    return None if value is None else str(value)


def _wrap_up(ctx: Context) -> dict[str, Any]:
    screened = next(
        (s for s in reversed(ctx.steps) if s.kind == "screen" and s.status == "succeeded"), None
    )
    if screened is None:
        raise Fail("There is no screening to summarise.")
    earlier = (screened.output or {})["data"]
    # Read the products again: a fresh reading can move a price out of the band.
    products = catalog.by_asins(ctx.actor, earlier["asins"])
    by_asin = {p.asin: p for p in products}
    kept = screen.screen(items(products), ctx.constraints).passed
    kept.sort(key=lambda item: (item.title.casefold(), item.asin))
    dropped = len(earlier["asins"]) - len(kept)

    plan = next((s for s in ctx.steps if s.kind == "plan" and s.status == "succeeded"), None)
    notes: list[str] = list((plan.output or {}).get("notes", [])) if plan else []
    if dropped:
        notes.append(
            f"{_count(dropped, 'product', 'products')} fitted at first but no longer "
            "after the figures were read again."
        )
    due = len(screen.reading_order(kept, ctx.today))
    if due:
        notes.append(
            f"{due} of the {_count(len(kept), 'product', 'products')} that fit "
            f"{'has' if due == 1 else 'have'} figures older than "
            f"{screen.STALE_AFTER_DAYS} days, or no size and weight."
        )
    failures = [
        f"{step.title}: {(step.error or {}).get('reason', 'failed')}"
        for step in ctx.steps
        if step.status == "failed_final"
    ]
    done = [s for s in ctx.steps if s.kind == "amazon_item" and s.status == "succeeded"]
    added = sum(1 for s in done if (s.output or {})["data"].get("created"))
    analysed = next(
        (s for s in reversed(ctx.steps) if s.kind == "analyse" and s.status == "succeeded"), None
    )
    challenged = next(
        (s for s in reversed(ctx.steps) if s.kind == "challenge" and s.status == "succeeded"),
        None,
    )
    scored = (analysed.output or {})["data"] if analysed else None
    if scored is not None:
        notes.extend(scored.get("carry", []))
    ranked = int(scored["counts"]["ranked"]) if scored else 0
    if not kept:
        summary = "No product in your catalog fits these constraints."
    else:
        summary = f"{_count(len(kept), 'product fits', 'products fit')} your constraints."
        if scored is None:
            pass
        elif ranked == len(kept):
            summary += " All are ranked." if ranked > 1 else " It is ranked."
        elif ranked:
            summary += f" {ranked} of them {'is' if ranked == 1 else 'are'} ranked."
        else:
            summary += " None could be ranked: each one says what is missing."
    ranking = (
        None
        if scored is None
        else {
            "profile": scored["profile"],
            "counts": scored["counts"],
            "kept": scored["kept"],
            "challenged": (challenged.output or {})["data"] if challenged else None,
        }
    )
    outcome = {
        "summary": summary,
        "ranking": ranking,
        "counts": {
            "screened": earlier["total"],
            "candidates": len(kept),
            "added": added,
            "read": len(done),
            "recall_searches": len(recalls_found(ctx.steps)),
            "interest_lookups": len(interest_found(ctx.steps)),
        },
        "rejected": earlier["rejected"],
        "candidates": [
            {
                "asin": item.asin,
                "title": item.title,
                "brand": by_asin[item.asin].brand,
                "category": item.category,
                "price": _text(item.price),
                "rating": _text(by_asin[item.asin].rating),
                "review_count": by_asin[item.asin].review_count,
                "bsr": by_asin[item.asin].bsr,
                "monthly_sales": by_asin[item.asin].monthly_sales,
                "monthly_revenue": _text(by_asin[item.asin].monthly_revenue),
                "observed_on": _text(item.observed_on),
            }
            for item in kept[:LISTED]
        ],
        "listed": min(len(kept), LISTED),
        "notes": notes,
        "failures": failures,
    }
    return result(
        summary,
        facts=[
            ("Products screened", str(earlier["total"])),
            ("Fit your constraints", str(len(kept))),
            ("Ranked", str(ranked)),
            ("Added from Amazon", str(added)),
            ("Read from Amazon", str(len(done))),
        ],
        notes=notes + failures,
        data={"result": outcome, "partial": bool(failures)},
    )


HANDLERS: dict[str, Handler] = {
    "plan": Handler(_plan),
    "amazon_search": Handler(_amazon_search, calls=1, fresh_for=timedelta(hours=1)),
    "amazon_item": Handler(_amazon_item, calls=2, fresh_for=timedelta(hours=24)),
    "screen": Handler(_screen),
    "recall_search": Handler(_recall_search, calls=1, fresh_for=sources.RECALLS_FRESH),
    "interest_lookup": Handler(_interest_lookup, calls=2, fresh_for=sources.INTEREST_FRESH),
    "analyse": Handler(_analyse),
    "challenge": Handler(_challenge),
    "wrap_up": Handler(_wrap_up),
}
