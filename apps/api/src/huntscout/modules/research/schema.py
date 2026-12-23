"""What a mission asks for, and what each depth of research is allowed to use."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated, Any, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)

from huntscout.modules.compliance import rules as compliance
from huntscout.modules.finance.money import Money, Rate, to_decimal

Depth = Literal["quick", "standard", "deep"]
CONSTRAINTS_VERSION = 1


def _clean(value: str) -> str:
    value = " ".join(value.split())
    if not value:
        raise ValueError("must not be empty")
    return value


Name = Annotated[str, AfterValidator(_clean), Field(max_length=80)]
# Words a person types: letters, digits and ordinary punctuation, nothing that is markup.
Words = Annotated[
    str, AfterValidator(_clean), Field(min_length=2, max_length=80, pattern=r"^[\w .,'&/()%+-]+$")
]
Country = Annotated[str, Field(pattern=r"^[A-Z]{2}$")]
RuleKey = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{1,40}$")]
Capital = Annotated[Decimal, BeforeValidator(to_decimal), Field(gt=0, le=Decimal("1e9"))]
Share = Annotated[Decimal, BeforeValidator(to_decimal), Field(gt=0, lt=1)]


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        if value.casefold() not in seen:
            seen.add(value.casefold())
            out.append(value)
    return out


class Constraints(BaseModel):
    """The limits a mission must stay inside. Version 1."""

    model_config = ConfigDict(extra="forbid")

    capital_usd: Capital
    objective: Annotated[str, Field(max_length=500)] = ""
    risk_tolerance: Literal["low", "medium", "high"] = "medium"
    categories_include: Annotated[list[Name], Field(max_length=20)] = []
    categories_exclude: Annotated[list[Name], Field(max_length=20)] = []
    price_min: Money | None = None
    price_max: Money | None = None
    target_margin_after_ads: Share
    max_lead_days: Annotated[int, Field(ge=1, le=365)] | None = None
    sourcing: Literal["any", "domestic", "countries"] = "any"
    sourcing_countries: Annotated[list[Country], Field(max_length=10)] = []
    fulfilment: Literal["FBA", "FBM"] = "FBA"
    # Words to search Amazon's catalog for, when the workspace's own account is connected.
    keywords: Annotated[list[Words], Field(max_length=5)] = []
    # Used only where no figure is known, and always shown as assumptions.
    ads_share: Rate | None = None
    return_rate: Rate | None = None
    landed_cost_share: Share | None = None
    # Units in a first order: with the capital it sets what one unit may cost.
    first_order_units: Annotated[int, Field(ge=1, le=1_000_000)] | None = None
    # Regulated kinds of product, by rule, that this mission may rank. A product of a kind
    # that is not named here is shown as blocked.
    allow_regulated: Annotated[list[RuleKey], Field(max_length=30)] = []

    @model_validator(mode="after")
    def consistent(self) -> Self:
        self.categories_include = _unique(self.categories_include)
        self.categories_exclude = _unique(self.categories_exclude)
        self.keywords = _unique(self.keywords)
        self.sourcing_countries = _unique(self.sourcing_countries)
        self.allow_regulated = _unique(self.allow_regulated)
        gated = compliance.CURRENT.gate_keys
        for key in self.allow_regulated:
            if key not in gated:
                raise ValueError(f"{key} is not a regulated kind of product that can be allowed")
        excluded = {name.casefold() for name in self.categories_exclude}
        both = [name for name in self.categories_include if name.casefold() in excluded]
        if both:
            raise ValueError(f"{both[0]} is both included and excluded")
        if (
            self.price_min is not None
            and self.price_max is not None
            and self.price_min >= self.price_max
        ):
            raise ValueError("the lowest price must be below the highest price")
        if self.sourcing == "countries" and not self.sourcing_countries:
            raise ValueError("name at least one country to source from")
        if self.sourcing != "countries" and self.sourcing_countries:
            raise ValueError("countries are only used when sourcing is set to countries")
        return self

    def stored(self) -> dict[str, Any]:
        return self.model_dump(mode="json")


class Limits(BaseModel):
    """Ceilings the user may set instead of the ones that come with the depth."""

    model_config = ConfigDict(extra="forbid")

    provider_calls: Annotated[int, Field(ge=0, le=500)] | None = None
    minutes: Annotated[int, Field(ge=1, le=120)] | None = None
    steps: Annotated[int, Field(ge=1, le=500)] | None = None


class MissionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, AfterValidator(_clean), Field(max_length=120)]
    depth: Depth = "standard"
    # Nothing a mission does today costs money. The cap is kept for paid services added later.
    spend_cap_usd: Money = Decimal(0)
    constraints: Constraints
    limits: Limits = Limits()


@dataclass(frozen=True)
class DepthPlan:
    steps: int
    provider_calls: int
    refinements: int
    seconds: int
    # How many catalog items may be read from Amazon again, and how many new items one
    # search may add to the catalog.
    read_items: int
    add_items: int
    # How many kinds of product may be searched for in the public record of recalls.
    recall_searches: int = 0
    # How many kinds of product may have their public interest read. Two calls each.
    interest_lookups: int = 0


DEPTHS: dict[str, DepthPlan] = {
    "quick": DepthPlan(
        steps=20, provider_calls=0, refinements=0, seconds=300, read_items=0, add_items=0
    ),
    "standard": DepthPlan(
        steps=60,
        provider_calls=40,
        refinements=1,
        seconds=900,
        read_items=10,
        add_items=5,
        recall_searches=15,
        interest_lookups=8,
    ),
    "deep": DepthPlan(
        steps=150,
        provider_calls=120,
        refinements=2,
        seconds=1800,
        read_items=30,
        add_items=10,
        recall_searches=50,
        interest_lookups=25,
    ),
}


def budget_for(depth: str, limits: dict[str, Any]) -> dict[str, Any]:
    plan = DEPTHS[depth]
    chosen = Limits.model_validate(limits)
    return {
        "steps": plan.steps if chosen.steps is None else chosen.steps,
        "provider_calls": (
            plan.provider_calls if chosen.provider_calls is None else chosen.provider_calls
        ),
        "refinements": plan.refinements,
        "seconds": plan.seconds if chosen.minutes is None else chosen.minutes * 60,
        "usd": "0.00",
        "model_tokens": 0,
    }
