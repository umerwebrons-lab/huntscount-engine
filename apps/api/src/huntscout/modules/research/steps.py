"""The work a run can do, one handler for each kind of step.

A handler reads and writes through the other modules' services, inside the transaction the
engine gives it. It returns what it found; the engine records the outcome.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from huntscout.core.config import Settings
from huntscout.modules.catalog import service as catalog
from huntscout.modules.identity.deps import OrgActor
from huntscout.modules.providers import service as sources
from huntscout.modules.research import screen
from huntscout.modules.research.models import Mission, Run, Step
from huntscout.modules.research.schema import DEPTHS, Constraints, DepthPlan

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
    can = wanted and usable
    words = list(constraints.keywords) if can and depth.add_items else []
    account = "Not connected" if not amazon.has_credential else "Connected" if usable else "Failing"
    return {
        "catalog": stats.model_dump(mode="json"),
        "amazon": account,
        "search_words": words,
        "read_amazon": bool(can and depth.read_items),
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
        },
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
    summary = (
        f"{_count(len(kept), 'product fits', 'products fit')} your constraints."
        if kept
        else "No product in your catalog fits these constraints."
    )
    outcome = {
        "summary": summary,
        "counts": {
            "screened": earlier["total"],
            "candidates": len(kept),
            "added": added,
            "read": len(done),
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
    "wrap_up": Handler(_wrap_up),
}
