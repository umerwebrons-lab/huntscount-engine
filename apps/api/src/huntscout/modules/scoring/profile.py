"""A scoring profile: what is measured, how a value becomes points, and how much it counts.

A profile is never changed once results have been scored with it. A change is a new version,
and old results keep the version they were scored with.

The curves in version 1 are judgement, not calibration: nobody has yet compared these scores
with what products went on to earn. The profile says so (`calibrated = False`) and every
screen that shows a score repeats it.
"""

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

D = Decimal
DataClass = Literal[
    "observed",
    "user_supplied",
    "provider_estimate",
    "platform_estimate",
    "assumption",
    "ai_inference",
]


@dataclass(frozen=True)
class Curve:
    """Straight lines between (value, points) pairs; flat before the first and after the last."""

    points: tuple[tuple[Decimal, Decimal], ...]

    def __post_init__(self) -> None:
        values = [value for value, _ in self.points]
        if len(values) < 2 or values != sorted(set(values)):
            raise ValueError("a curve needs at least two points in rising order of value")
        if any(not 0 <= points <= 100 for _, points in self.points):
            raise ValueError("points run from 0 to 100")

    def at(self, value: Decimal) -> Decimal:
        first_value, first_points = self.points[0]
        if value <= first_value:
            return first_points
        for (low, low_points), (high, high_points) in zip(
            self.points, self.points[1:], strict=False
        ):
            if value <= high:
                return low_points + (high_points - low_points) * (value - low) / (high - low)
        return self.points[-1][1]

    @property
    def rising(self) -> bool:
        """True when a larger value earns more points."""
        return self.points[-1][1] >= self.points[0][1]


def curve(*pairs: tuple[str, int]) -> Curve:
    return Curve(tuple((D(value), D(points)) for value, points in pairs))


@dataclass(frozen=True)
class MetricSpec:
    key: str
    label: str
    # Its share of its dimension.
    weight: Decimal
    curve: Curve
    # Without a required metric the whole dimension is unknown.
    required: bool = False
    # Days after which the evidence counts half. None: it does not age.
    half_life_days: int | None = 30


@dataclass(frozen=True)
class DimensionSpec:
    key: str
    label: str
    weight: Decimal
    metrics: tuple[MetricSpec, ...]


@dataclass(frozen=True)
class Profile:
    version: str
    calibrated: bool
    dimensions: tuple[DimensionSpec, ...]
    # What an unknown dimension counts as in the headline score: a deliberate penalty.
    unknown_points: Decimal
    # Below this much known weight a result is not ranked.
    min_known_weight: Decimal
    # Dimensions that must be known for a result to be ranked.
    must_know: tuple[str, ...]
    class_weights: dict[str, Decimal]
    # What evidence from a single source counts; two independent sources count in full.
    one_source: Decimal
    high_confidence: Decimal
    medium_confidence: Decimal

    def __post_init__(self) -> None:
        if sum((d.weight for d in self.dimensions), D(0)) != 1:
            raise ValueError("dimension weights must add up to 1")
        keys = [m.key for d in self.dimensions for m in d.metrics]
        if len(keys) != len(set(keys)):
            raise ValueError("metric keys must be unique across the profile")
        for dimension in self.dimensions:
            if sum((m.weight for m in dimension.metrics), D(0)) != 1:
                raise ValueError(f"metric weights in {dimension.key} must add up to 1")
            if not any(m.required for m in dimension.metrics):
                raise ValueError(f"{dimension.key} needs at least one required metric")
        if set(self.must_know) - {d.key for d in self.dimensions}:
            raise ValueError("must_know names an unknown dimension")

    def dimension(self, key: str) -> DimensionSpec:
        return next(d for d in self.dimensions if d.key == key)

    def metric(self, key: str) -> MetricSpec:
        return next(m for d in self.dimensions for m in d.metrics if m.key == key)


PROFILE_V1 = Profile(
    version="v1-uncalibrated",
    calibrated=False,
    unknown_points=D(35),
    min_known_weight=D("0.65"),
    must_know=("demand", "profitability"),
    class_weights={
        "observed": D("1.00"),
        "user_supplied": D("0.85"),
        "provider_estimate": D("0.65"),
        "platform_estimate": D("0.50"),
        "assumption": D("0.30"),
        "ai_inference": D("0.25"),
    },
    one_source=D("0.85"),
    high_confidence=D("0.70"),
    medium_confidence=D("0.45"),
    dimensions=(
        DimensionSpec(
            "demand",
            "Demand",
            D("0.20"),
            (
                MetricSpec(
                    "monthly_units",
                    "Units sold a month",
                    D("0.7"),
                    curve(
                        ("0", 0),
                        ("50", 10),
                        ("150", 35),
                        ("300", 55),
                        ("600", 75),
                        ("1500", 90),
                        ("3000", 100),
                    ),
                    required=True,
                ),
                MetricSpec(
                    "demand_trend",
                    "Change in units over 90 days",
                    D("0.3"),
                    curve(("-0.5", 0), ("-0.2", 30), ("0", 55), ("0.2", 80), ("0.5", 100)),
                ),
            ),
        ),
        DimensionSpec(
            "profitability",
            "Profitability",
            D("0.20"),
            (
                MetricSpec(
                    "cost_headroom",
                    "Highest landed cost as a share of the price",
                    D("0.6"),
                    curve(("0.05", 0), ("0.15", 30), ("0.25", 60), ("0.35", 85), ("0.45", 100)),
                    required=True,
                    half_life_days=14,
                ),
                MetricSpec(
                    "unit_profit",
                    "Profit a unit after ads at that cost",
                    D("0.4"),
                    curve(("1", 0), ("2.5", 35), ("5", 65), ("8", 85), ("12", 100)),
                    required=True,
                    half_life_days=14,
                ),
            ),
        ),
        DimensionSpec(
            "competition",
            "Competition opportunity",
            D("0.15"),
            (
                MetricSpec(
                    "reviews",
                    "Reviews on the listing",
                    D("0.45"),
                    curve(
                        ("0", 100),
                        ("100", 90),
                        ("300", 75),
                        ("1000", 50),
                        ("3000", 25),
                        ("10000", 0),
                    ),
                    required=True,
                ),
                MetricSpec(
                    "revenue_per_review",
                    "Revenue a month for each review",
                    D("0.35"),
                    curve(("2", 0), ("10", 30), ("30", 60), ("80", 85), ("200", 100)),
                ),
                MetricSpec(
                    "top_brand_share",
                    "Largest brand's share of the category's revenue",
                    D("0.20"),
                    curve(("0.2", 100), ("0.4", 70), ("0.6", 35), ("0.8", 0)),
                ),
            ),
        ),
        DimensionSpec(
            "differentiation",
            "Room to do better",
            D("0.15"),
            (
                MetricSpec(
                    "rating",
                    "Star rating",
                    D("1"),
                    curve(
                        ("3.5", 100),
                        ("4.0", 80),
                        ("4.3", 55),
                        ("4.5", 35),
                        ("4.7", 15),
                        ("4.9", 0),
                    ),
                    required=True,
                ),
            ),
        ),
        DimensionSpec(
            "sourcing",
            "Sourcing feasibility",
            D("0.10"),
            (
                MetricSpec(
                    "quote_fit",
                    "Best quote against the highest landed cost",
                    D("1"),
                    curve(("0.6", 100), ("0.8", 80), ("1.0", 50), ("1.2", 15), ("1.5", 0)),
                    required=True,
                    half_life_days=45,
                ),
            ),
        ),
        DimensionSpec(
            "stability",
            "Stability",
            D("0.08"),
            (
                MetricSpec(
                    "price_volatility",
                    "How much the price moves",
                    D("0.5"),
                    curve(("0.02", 100), ("0.08", 75), ("0.15", 45), ("0.30", 0)),
                    required=True,
                    half_life_days=14,
                ),
                MetricSpec(
                    "rank_volatility",
                    "How much the sales rank moves",
                    D("0.5"),
                    curve(("0.1", 100), ("0.3", 70), ("0.6", 35), ("1.0", 0)),
                    half_life_days=14,
                ),
            ),
        ),
        DimensionSpec(
            "compliance",
            "Compliance and safety risk",
            D("0.07"),
            (
                MetricSpec(
                    "compliance_burden",
                    "Rules this kind of product falls under",
                    D("0.7"),
                    # No rule matching is not a clearance, so it does not earn full points.
                    curve(("0", 85), ("1", 60), ("2", 40), ("4", 10), ("6", 0)),
                    required=True,
                    half_life_days=None,
                ),
                MetricSpec(
                    "recalls",
                    "Recalls of this kind of product in five years",
                    D("0.3"),
                    curve(("0", 100), ("2", 75), ("5", 50), ("15", 15), ("30", 0)),
                ),
            ),
        ),
        DimensionSpec(
            "capital",
            "Capital efficiency",
            D("0.05"),
            (
                MetricSpec(
                    "first_order_share",
                    "First order as a share of your capital",
                    D("1"),
                    curve(("0.15", 100), ("0.35", 80), ("0.6", 55), ("1.0", 25), ("1.5", 0)),
                    required=True,
                    half_life_days=14,
                ),
            ),
        ),
    ),
)

PROFILES: dict[str, Profile] = {PROFILE_V1.version: PROFILE_V1}
