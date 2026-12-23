"""The wide screen: which products fit a mission's categories and price band. Pure."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from huntscout.modules.research.schema import Constraints

REASONS = {
    "no_price": "No price is known",
    "excluded_category": "In a category you excluded",
    "not_in_categories": "Not in a category you chose",
    "below_price": "Below your price band",
    "above_price": "Above your price band",
}
# A reading older than this is worth taking again before it is relied on.
STALE_AFTER_DAYS = 7
# How far a proposal to widen the price band reaches on each side.
WIDEN_BY = Decimal("0.25")
_CENT = Decimal("0.01")
_SEPARATORS = re.compile(r"\s*[>›/|]\s*")


@dataclass(frozen=True)
class Item:
    """What the screen needs to know about one product."""

    asin: str
    title: str
    category: str
    price: Decimal | None
    observed_on: date | None
    # True when length, width, height and weight are all known.
    measured: bool


@dataclass(frozen=True)
class Near:
    """What a wider price band would add to the products that pass."""

    count: int
    price_min: Decimal | None
    price_max: Decimal | None


@dataclass(frozen=True)
class Screened:
    passed: list[Item]
    rejected: dict[str, int]
    near: Near | None


def levels(category: str) -> list[str]:
    """The levels of a category path, from the widest to the narrowest."""
    return [level for level in _SEPARATORS.split(category.strip()) if level]


def in_category(category: str, names: Iterable[str]) -> bool:
    """True when the product's category, or one level of its path, is one of the names."""
    found = {level.casefold() for level in levels(category)}
    found.add(category.strip().casefold())
    return any(name.casefold() in found for name in names)


def reason(item: Item, constraints: Constraints) -> str | None:
    """Why a product is left out, or None when it fits."""
    if constraints.categories_exclude and in_category(
        item.category, constraints.categories_exclude
    ):
        return "excluded_category"
    if constraints.categories_include and not in_category(
        item.category, constraints.categories_include
    ):
        return "not_in_categories"
    if item.price is None:
        return "no_price"
    if constraints.price_min is not None and item.price < constraints.price_min:
        return "below_price"
    if constraints.price_max is not None and item.price > constraints.price_max:
        return "above_price"
    return None


def _cents(value: Decimal) -> Decimal:
    return value.quantize(_CENT, ROUND_HALF_UP)


def wider(constraints: Constraints) -> tuple[Decimal | None, Decimal | None]:
    low = None if constraints.price_min is None else _cents(constraints.price_min * (1 - WIDEN_BY))
    high = None if constraints.price_max is None else _cents(constraints.price_max * (1 + WIDEN_BY))
    return low, high


def screen(items: Iterable[Item], constraints: Constraints) -> Screened:
    passed: list[Item] = []
    rejected = dict.fromkeys(REASONS, 0)
    low, high = wider(constraints)
    near = 0
    for item in items:
        why = reason(item, constraints)
        if why is None:
            passed.append(item)
            continue
        rejected[why] += 1
        if item.price is not None and (
            (why == "below_price" and low is not None and item.price >= low)
            or (why == "above_price" and high is not None and item.price <= high)
        ):
            near += 1
    found = Near(near, low, high) if near else None
    return Screened(passed, {name: count for name, count in rejected.items() if count}, found)


def needs_reading(item: Item, today: date) -> bool:
    """True when the product's figures are old or its size and weight are not known."""
    if not item.measured or item.observed_on is None:
        return True
    return (today - item.observed_on).days > STALE_AFTER_DAYS


def reading_order(items: Iterable[Item], today: date) -> list[str]:
    """The products worth reading again, the least known and the oldest first."""
    due = [item for item in items if needs_reading(item, today)]
    due.sort(key=lambda item: (item.measured, item.observed_on or date.min, item.asin))
    return [item.asin for item in due]
