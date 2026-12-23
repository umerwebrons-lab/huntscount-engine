"""Turns measured values into a score, a range, a confidence and a place in the order.

Order of evaluation (docs/10-scoring-spec.md): hard gates, dimension scores, the weighted
total with its range, evidence confidence, ranking. Nothing here guesses: a dimension without
its required evidence is unknown, and the result says what an unknown could be worth.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Context, Decimal, localcontext
from typing import Literal

from huntscout.modules.scoring.profile import DimensionSpec, MetricSpec, Profile

Status = Literal["ranked", "insufficient_evidence", "excluded", "blocked"]
Band = Literal["high", "medium", "low"]

_CONTEXT = Context(prec=28, rounding=ROUND_HALF_UP)
_ZERO = Decimal(0)
_HUNDRED = Decimal(100)
_HALF = Decimal("0.5")
_TENTH = Decimal("0.1")
_THOUSANDTH = Decimal("0.001")

# How much the evidence counts in the order of results, by the user's appetite for risk.
# Medium is the specification's own formula: score x (0.7 + 0.3 x confidence).
CONFIDENCE_SHARE: dict[str, Decimal] = {
    "low": Decimal("0.5"),
    "medium": Decimal("0.3"),
    "high": Decimal("0.15"),
}


@dataclass(frozen=True)
class Metric:
    """One measured value and what is known about where it came from."""

    value: Decimal
    data_class: str
    # Age of the oldest reading behind the value. None: it does not age.
    age_days: int | None = None
    # Independent sources that agree on it.
    sources: int = 1


@dataclass(frozen=True)
class Gate:
    key: str
    outcome: Literal["excluded", "blocked"]
    reason: str


@dataclass(frozen=True)
class MetricScore:
    key: str
    label: str
    value: Decimal
    points: Decimal
    # Its share of the dimension's score, among the metrics that were known.
    share: Decimal
    confidence: Decimal
    data_class: str
    age_days: int | None
    sources: int


@dataclass(frozen=True)
class DimensionScore:
    key: str
    label: str
    weight: Decimal
    # None when the dimension is unknown.
    points: Decimal | None
    confidence: Decimal | None
    # Points this dimension adds to the headline score (the unknown penalty when unknown).
    contribution: Decimal
    # How much of the dimension's evidence was there, from 0 to 1.
    completeness: Decimal
    metrics: tuple[MetricScore, ...]
    missing: tuple[str, ...]


@dataclass(frozen=True)
class Result:
    profile: str
    status: Status
    # Unknown dimensions count as the profile's penalty in `score`, as 0 in `low` and as
    # 100 in `high`.
    score: Decimal
    low: Decimal
    high: Decimal
    known_weight: Decimal
    # None when nothing is known.
    confidence: Decimal | None
    band: Band | None
    # The value results are ordered by. None when the result is not ranked.
    rank_value: Decimal | None
    dimensions: tuple[DimensionScore, ...]
    gates: tuple[Gate, ...]


def _metric_confidence(profile: Profile, spec: MetricSpec, metric: Metric) -> Decimal:
    try:
        weight = profile.class_weights[metric.data_class]
    except KeyError as exc:
        raise ValueError(f"{metric.data_class!r} is not a data class that can be scored") from exc
    freshness = Decimal(1)
    if spec.half_life_days is not None and metric.age_days is not None and metric.age_days > 0:
        freshness = _HALF ** (Decimal(metric.age_days) / Decimal(spec.half_life_days))
    corroboration = Decimal(1) if metric.sources >= 2 else profile.one_source
    return weight * freshness * corroboration


def _dimension(
    profile: Profile, spec: DimensionSpec, metrics: Mapping[str, Metric]
) -> DimensionScore:
    present = [m for m in spec.metrics if m.key in metrics]
    missing = tuple(m.key for m in spec.metrics if m.key not in metrics)
    known = all(m.key in metrics for m in spec.metrics if m.required)
    if not known:
        return DimensionScore(
            key=spec.key,
            label=spec.label,
            weight=spec.weight,
            points=None,
            confidence=None,
            contribution=spec.weight * profile.unknown_points,
            completeness=_ZERO,
            metrics=(),
            missing=missing,
        )
    there = sum((m.weight for m in present), _ZERO)
    scored = []
    points = _ZERO
    confidence = _ZERO
    for m in present:
        value = metrics[m.key]
        share = m.weight / there
        metric_points = m.curve.at(value.value)
        metric_confidence = _metric_confidence(profile, m, value)
        points += share * metric_points
        confidence += share * metric_confidence
        scored.append(
            MetricScore(
                key=m.key,
                label=m.label,
                value=value.value,
                points=metric_points,
                share=share,
                confidence=metric_confidence,
                data_class=value.data_class,
                age_days=value.age_days,
                sources=value.sources,
            )
        )
    return DimensionScore(
        key=spec.key,
        label=spec.label,
        weight=spec.weight,
        points=points,
        # Missing optional evidence lowers confidence, never the points.
        confidence=confidence * there,
        contribution=spec.weight * points,
        completeness=there,
        metrics=tuple(scored),
        missing=missing,
    )


def _round(result: Result) -> Result:
    def tenth(value: Decimal) -> Decimal:
        return value.quantize(_TENTH, ROUND_HALF_UP)

    def thousandth(value: Decimal | None) -> Decimal | None:
        return None if value is None else value.quantize(_THOUSANDTH, ROUND_HALF_UP)

    return Result(
        profile=result.profile,
        status=result.status,
        score=tenth(result.score),
        low=tenth(result.low),
        high=tenth(result.high),
        known_weight=result.known_weight,
        confidence=thousandth(result.confidence),
        band=result.band,
        rank_value=thousandth(result.rank_value),
        dimensions=tuple(
            DimensionScore(
                key=d.key,
                label=d.label,
                weight=d.weight,
                points=None if d.points is None else tenth(d.points),
                confidence=thousandth(d.confidence),
                contribution=tenth(d.contribution),
                completeness=d.completeness.quantize(_THOUSANDTH, ROUND_HALF_UP),
                metrics=tuple(
                    MetricScore(
                        key=m.key,
                        label=m.label,
                        value=m.value,
                        points=tenth(m.points),
                        share=m.share.quantize(_THOUSANDTH, ROUND_HALF_UP),
                        confidence=m.confidence.quantize(_THOUSANDTH, ROUND_HALF_UP),
                        data_class=m.data_class,
                        age_days=m.age_days,
                        sources=m.sources,
                    )
                    for m in d.metrics
                ),
                missing=d.missing,
            )
            for d in result.dimensions
        ),
        gates=result.gates,
    )


def band_of(profile: Profile, confidence: Decimal) -> Band:
    if confidence >= profile.high_confidence:
        return "high"
    if confidence >= profile.medium_confidence:
        return "medium"
    return "low"


def score(
    profile: Profile,
    metrics: Mapping[str, Metric],
    gates: Sequence[Gate] = (),
    risk_tolerance: str = "medium",
) -> Result:
    """Scores one opportunity. The same inputs always give the same result."""
    known_keys = {m.key for d in profile.dimensions for m in d.metrics}
    unknown = set(metrics) - known_keys
    if unknown:
        raise ValueError(f"metrics the profile does not know: {sorted(unknown)}")
    share = CONFIDENCE_SHARE[risk_tolerance]

    with localcontext(_CONTEXT):
        dimensions = tuple(_dimension(profile, d, metrics) for d in profile.dimensions)
        known = [d for d in dimensions if d.points is not None]
        known_weight = sum((d.weight for d in known), _ZERO)
        total = sum((d.contribution for d in dimensions), _ZERO)
        low = sum((d.weight * (d.points or _ZERO) for d in known), _ZERO)
        high = low + (1 - known_weight) * _HUNDRED
        confidence = (
            sum((d.weight * (d.confidence or _ZERO) for d in known), _ZERO) / known_weight
            if known
            else None
        )

        status: Status
        if any(g.outcome == "blocked" for g in gates):
            status = "blocked"
        elif any(g.outcome == "excluded" for g in gates):
            status = "excluded"
        elif known_weight < profile.min_known_weight or any(
            d.points is None for d in dimensions if d.key in profile.must_know
        ):
            status = "insufficient_evidence"
        else:
            status = "ranked"

        rank_value = (
            total * (1 - share + share * confidence)
            if status == "ranked" and confidence is not None
            else None
        )
        return _round(
            Result(
                profile=profile.version,
                status=status,
                score=total,
                low=low,
                high=high,
                known_weight=known_weight,
                confidence=confidence,
                # From the rounded figure, so the band always agrees with the number shown.
                band=(
                    None
                    if confidence is None
                    else band_of(profile, confidence.quantize(_THOUSANDTH, ROUND_HALF_UP))
                ),
                rank_value=rank_value,
                dimensions=dimensions,
                gates=tuple(gates),
            )
        )


def order(results: Sequence[tuple[str, Result]]) -> list[str]:
    """The keys of the ranked results, best first. Ties go to the better score, then the key."""
    ranked = [(key, r) for key, r in results if r.rank_value is not None]
    ranked.sort(key=lambda item: (-(item[1].rank_value or _ZERO), -item[1].score, item[0]))
    return [key for key, _ in ranked]
