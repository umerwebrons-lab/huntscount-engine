"""Opportunities as stored and as the API shows them.

A run writes its opportunities once, with the evidence behind each. They are a record of
what the run found with the figures it had: later changes to the catalog do not alter them.
"""

from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel
from sqlalchemy import case, delete, func, insert, select
from sqlalchemy.orm import Session

from huntscout.core.errors import not_found
from huntscout.modules.identity.deps import OrgActor
from huntscout.modules.research import critique
from huntscout.modules.research.analysis import Analysed, Setting
from huntscout.modules.research.economics import Economics
from huntscout.modules.research.models import Evidence, Mission, Opportunity, Run
from huntscout.modules.scoring import engine as scoring
from huntscout.modules.scoring.profile import PROFILES

_CENT = Decimal("0.01")
_FOUR = Decimal("0.0001")
_SIX = Decimal("0.000001")
STATUSES = ("ranked", "insufficient_evidence", "excluded", "blocked")
# The most opportunities one run keeps: the best ranked ones, and as many of the others.
KEEP_RANKED = 200
KEEP_OTHER = 200


def _money(value: Decimal) -> str:
    return str(value.quantize(_CENT, ROUND_HALF_UP))


def _rate(value: Decimal) -> str:
    return str(value.quantize(_FOUR, ROUND_HALF_UP))


def _text(value: Decimal | None) -> str | None:
    return None if value is None else str(value)


def _plain(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _measure(value: Decimal) -> str:
    """A metric's value as kept: six decimal places are more than any curve can tell apart."""
    return _plain(value.quantize(_SIX, ROUND_HALF_UP))


# --- what is stored ------------------------------------------------------------------------


def _economics(a: Analysed) -> dict[str, Any] | None:
    eco: Economics | None = a.economics
    if eco is None:
        return None
    return {
        "price": _money(eco.price),
        "feasible": eco.feasible,
        "margin_ceiling": _money(eco.margin_ceiling),
        "capital_ceiling": _money(eco.capital_ceiling),
        "ceiling": _money(eco.ceiling),
        "binding": eco.binding,
        "headroom": _rate(eco.headroom),
        "unit_profit": _money(eco.unit_profit),
        "margin_at_ceiling": _rate(eco.margin_at_ceiling),
        "first_order_units": eco.first_order_units,
        "first_order_cost": _money(eco.first_order_cost),
        "first_order_share": _rate(eco.first_order_share),
        "lines": [
            {"key": line.key, "label": line.label, "amount": _money(line.amount)}
            for line in eco.lines
        ],
        "assumed": (
            None
            if eco.assumed is None
            else {
                "landed": _money(eco.assumed.landed),
                "unit_profit": _money(eco.assumed.unit_profit),
                "margin_after_ads": _rate(eco.assumed.margin_after_ads),
                "unit_roi": (None if eco.assumed.unit_roi is None else _rate(eco.assumed.unit_roi)),
                "meets_target": eco.assumed.meets_target,
                "first_order_cost": _money(eco.assumed.first_order_cost),
                "within_capital": eco.assumed.within_capital,
            }
        ),
        "fee_category": (
            None
            if a.fee_category is None
            else {
                "key": a.fee_category.key,
                "label": a.fee_category.label,
                "how": a.fee_category.how,
                "matched": a.fee_category.matched,
            }
        ),
        "size_tier": a.size_tier,
        "oversize": a.oversize,
        "storage_included": a.storage_included,
        "draft_fees": list(a.draft_fees),
    }


def _dimensions(a: Analysed) -> list[dict[str, Any]]:
    profile = PROFILES[a.result.profile]
    labels = {m.key: m.label for d in profile.dimensions for m in d.metrics}
    return [
        {
            "key": d.key,
            "label": d.label,
            "weight": _plain(d.weight),
            "points": _text(d.points),
            "confidence": _text(d.confidence),
            "contribution": str(d.contribution),
            "completeness": str(d.completeness),
            "missing": list(d.missing),
            "missing_labels": [labels.get(key, key) for key in d.missing],
            "metrics": [
                {
                    "key": m.key,
                    "label": m.label,
                    "value": _measure(m.value),
                    "shown": a.shown.get(m.key, _measure(m.value)),
                    "points": str(m.points),
                    "share": str(m.share),
                    "confidence": str(m.confidence),
                    "data_class": m.data_class,
                    "age_days": m.age_days,
                    "sources": m.sources,
                    "evidence": list(a.cites.get(m.key, ())),
                }
                for m in d.metrics
            ],
        }
        for d in a.result.dimensions
    ]


def detail_of(a: Analysed, setting: Setting) -> dict[str, Any]:
    """Everything about one analysed product that is kept with its score."""
    plan = setting.plan
    peers = a.peers
    return {
        "figures": a.figures,
        "dimensions": _dimensions(a),
        "gates": [{"key": g.key, "outcome": g.outcome, "reason": g.reason} for g in a.result.gates],
        "economics": _economics(a),
        "economics_unavailable": a.economics_unavailable,
        "market": (
            None
            if peers is None
            else {
                "category": peers.category,
                "products": peers.count,
                "with_revenue": peers.with_revenue,
                "top_brand": peers.top_brand,
                "top_brand_share": (
                    None if peers.top_brand_share is None else _rate(peers.top_brand_share)
                ),
                "median_reviews": peers.median_reviews,
                "median_price": (
                    None if peers.median_price is None else _money(peers.median_price)
                ),
            }
        ),
        "findings": [
            {
                "key": f.key,
                "dimension": f.dimension,
                "text": f.text,
                "evidence": list(f.evidence),
            }
            for f in a.findings
        ],
        "levers": [{"dimension": lever.dimension, "text": lever.text} for lever in a.levers],
        "plan": {
            "capital": _money(plan.capital),
            "target_margin": _rate(plan.target_margin),
            "ads_share": _rate(plan.ads_share),
            "return_rate": _rate(plan.return_rate),
            "first_order_units": plan.first_order_units,
            "landed_cost_share": (
                None if plan.landed_cost_share is None else _rate(plan.landed_cost_share)
            ),
            "defaults": sorted(setting.defaults),
        },
        "risk_tolerance": setting.risk_tolerance,
        "unknown_points": _plain(setting.profile.unknown_points),
        "compliance": a.compliance,
        "recalls": a.recalls,
        "interest": a.interest,
        "critique": None,
    }


def keep(analysed: Sequence[Analysed]) -> tuple[list[Analysed], dict[str, int], dict[str, int]]:
    """Orders the results and says which are kept: (kept, ranks by ASIN, counts by status)."""
    by_asin = {a.asin: a for a in analysed}
    ranked = scoring.order([(a.asin, a.result) for a in analysed])
    ranks = {asin: place for place, asin in enumerate(ranked, start=1)}
    counts = dict.fromkeys(STATUSES, 0)
    for a in analysed:
        counts[a.result.status] += 1
    others = sorted(
        (a for a in analysed if a.result.status != "ranked"),
        key=lambda a: (STATUSES.index(a.result.status), -a.result.score, a.asin),
    )
    kept = [by_asin[asin] for asin in ranked[:KEEP_RANKED]] + others[:KEEP_OTHER]
    return kept, ranks, counts


def blocked_kinds(analysed: Sequence[Analysed]) -> list[dict[str, Any]]:
    """The regulated kinds that keep results out of the order, with how many each holds back."""
    found: dict[str, dict[str, Any]] = {}
    for a in analysed:
        for rule in a.compliance.get("matched", []):
            if rule.get("blocks"):
                kind = found.setdefault(
                    str(rule["key"]), {"key": rule["key"], "label": rule["label"], "count": 0}
                )
                kind["count"] += 1
    return sorted(found.values(), key=lambda kind: (-int(kind["count"]), str(kind["key"])))


def store(
    session: Session,
    org_id: UUID,
    run_id: UUID,
    kept: Sequence[Analysed],
    ranks: dict[str, int],
    setting: Setting,
) -> None:
    """Writes a run's opportunities and their evidence, replacing what it wrote before."""
    session.execute(delete(Evidence).where(Evidence.org_id == org_id, Evidence.run_id == run_id))
    session.execute(
        delete(Opportunity).where(Opportunity.org_id == org_id, Opportunity.run_id == run_id)
    )
    rows: list[dict[str, Any]] = []
    facts: list[dict[str, Any]] = []
    for a in kept:
        opportunity_id = uuid4()
        r = a.result
        rows.append(
            {
                "id": opportunity_id,
                "org_id": org_id,
                "run_id": run_id,
                "asin": a.asin,
                "title": a.title[:500],
                "brand": a.brand[:200],
                "category": a.category[:300],
                "status": r.status,
                "rank": ranks.get(a.asin),
                "score": r.score,
                "score_low": r.low,
                "score_high": r.high,
                "known_weight": r.known_weight,
                "confidence": r.confidence,
                "band": r.band,
                "rank_value": r.rank_value,
                "profile": r.profile,
                "verdict": None,
                "detail": detail_of(a, setting),
            }
        )
        facts.extend(
            {
                "id": uuid4(),
                "org_id": org_id,
                "run_id": run_id,
                "opportunity_id": opportunity_id,
                "position": position,
                "key": fact.key,
                "label": fact.label,
                "value": fact.value[:300],
                "kind": fact.kind,
                "data_class": fact.data_class,
                "source": fact.source[:300],
                "observed_on": fact.observed_on,
                "method": fact.method[:500],
                "inputs": list(fact.inputs),
            }
            for position, fact in enumerate(a.facts, start=1)
        )
    if rows:
        session.execute(insert(Opportunity), rows)
    if facts:
        session.execute(insert(Evidence), facts)
    session.flush()


def challenge_all(session: Session, org_id: UUID, run_id: UUID, today: date) -> dict[str, int]:
    """Argues against every stored opportunity of a run and records the outcome."""
    opportunities = session.scalars(
        select(Opportunity).where(Opportunity.org_id == org_id, Opportunity.run_id == run_id)
    ).all()
    evidence: dict[UUID, list[dict[str, Any]]] = {}
    for row in session.scalars(
        select(Evidence).where(Evidence.org_id == org_id, Evidence.run_id == run_id)
    ):
        evidence.setdefault(row.opportunity_id, []).append(
            {
                "key": row.key,
                "label": row.label,
                "kind": row.kind,
                "data_class": row.data_class,
                "source": row.source,
                "observed_on": row.observed_on,
            }
        )
    tally = {"challenged": 0, "holds": 0, "weak": 0, "doubts": 0, "dropped": 0, "cited": 0}
    for opportunity in opportunities:
        verdict = critique.challenge(
            opportunity.detail, evidence.get(opportunity.id, []), opportunity.status, today
        )
        detail = dict(opportunity.detail)
        detail["findings"] = verdict.findings
        detail["critique"] = {
            "verdict": verdict.verdict,
            "doubts": [
                {
                    "key": doubt.key,
                    "severity": doubt.severity,
                    "text": doubt.text,
                    "evidence": list(doubt.evidence),
                }
                for doubt in verdict.doubts
            ],
            "citations_checked": verdict.cited,
            "findings_dropped": verdict.dropped,
        }
        opportunity.detail = detail
        opportunity.verdict = verdict.verdict
        tally["challenged"] += 1
        tally["doubts"] += len(verdict.doubts)
        tally["dropped"] += verdict.dropped
        tally["cited"] += verdict.cited
        if verdict.verdict is not None:
            tally[verdict.verdict] += 1
    session.flush()
    return tally


# --- what the API returns ------------------------------------------------------------------


class OpportunityRow(BaseModel):
    id: UUID
    run_id: UUID
    asin: str
    title: str
    brand: str
    category: str
    status: str
    rank: int | None
    score: str
    score_low: str
    score_high: str
    known_weight: str
    confidence: str | None
    band: str | None
    verdict: str | None
    # The most one unit may cost to land, where it could be worked out.
    ceiling: str | None
    price: str | None
    monthly_units: str | None
    review_count: int | None
    # For a result that is not ranked: why.
    reason: str | None
    doubts: int | None
    # The same doubts by how much each one matters: serious, caution, note.
    doubts_by: dict[str, int] | None


class EvidenceOut(BaseModel):
    key: str
    label: str
    value: str
    kind: str
    data_class: str
    source: str
    observed_on: date | None
    method: str
    inputs: list[str]


class ProfileOut(BaseModel):
    version: str
    calibrated: bool


class OpportunityOut(OpportunityRow):
    mission_id: UUID
    mission_name: str
    run_attempt: int
    profile: ProfileOut
    detail: dict[str, Any]
    evidence: list[EvidenceOut]
    created_at: datetime


class OpportunityList(BaseModel):
    profile: ProfileOut | None
    counts: dict[str, int]
    items: list[OpportunityRow]


def profile_of(version: str) -> ProfileOut:
    known = PROFILES.get(version)
    return ProfileOut(version=version, calibrated=bool(known and known.calibrated))


def _reason(opportunity: Opportunity) -> str | None:
    if opportunity.status == "ranked":
        return None
    detail = opportunity.detail
    gates = detail.get("gates", [])
    if gates:
        wanted = "blocked" if opportunity.status == "blocked" else "excluded"
        for gate in gates:
            if gate.get("outcome") == wanted:
                reason = str(gate.get("reason", ""))
                checked = detail.get("compliance") or {}
                more = [
                    str(rule.get("named", ""))
                    for rule in checked.get("matched", [])
                    if rule.get("blocks")
                ][1:]
                if wanted == "blocked" and more:
                    reason += f" The same holds for {' and '.join(more)}."
                return reason
    unknown = [
        str(d.get("label", "")).lower()
        for d in detail.get("dimensions", [])
        if d.get("points") is None and d.get("key") in ("demand", "profitability")
    ]
    if unknown:
        cause = detail.get("economics_unavailable")
        text = f"Not enough is known about {' and '.join(unknown)}."
        return f"{text} {cause}" if cause and "profitability" in unknown else text
    return "Too little of the score rests on evidence to place it in the order."


def row_of(opportunity: Opportunity) -> OpportunityRow:
    detail = opportunity.detail
    economics = detail.get("economics") or {}
    figures = detail.get("figures", {})
    units = next(
        (
            m.get("value")
            for d in detail.get("dimensions", [])
            for m in d.get("metrics", [])
            if m.get("key") == "monthly_units"
        ),
        None,
    )
    doubts = detail.get("critique")
    by: dict[str, int] | None = None
    if doubts is not None:
        by = {"serious": 0, "caution": 0, "note": 0}
        for doubt in doubts.get("doubts", []):
            severity = str(doubt.get("severity", ""))
            by[severity if severity in by else "note"] += 1
    return OpportunityRow(
        id=opportunity.id,
        run_id=opportunity.run_id,
        asin=opportunity.asin,
        title=opportunity.title,
        brand=opportunity.brand,
        category=opportunity.category,
        status=opportunity.status,
        rank=opportunity.rank,
        score=str(opportunity.score),
        score_low=str(opportunity.score_low),
        score_high=str(opportunity.score_high),
        known_weight=str(opportunity.known_weight),
        confidence=_text(opportunity.confidence),
        band=opportunity.band,
        verdict=opportunity.verdict,
        ceiling=economics.get("ceiling") if economics.get("feasible") else None,
        price=figures.get("price"),
        monthly_units=(
            None if units is None else str(Decimal(str(units)).to_integral_value(ROUND_HALF_UP))
        ),
        review_count=figures.get("review_count"),
        reason=_reason(opportunity),
        doubts=None if doubts is None else len(doubts.get("doubts", [])),
        doubts_by=by,
    )


def _run(actor: OrgActor, run_id: UUID) -> Run:
    run = actor.session.scalar(select(Run).where(Run.org_id == actor.org_id, Run.id == run_id))
    if run is None:
        raise not_found()
    return run


def list_for_run(actor: OrgActor, run_id: UUID) -> OpportunityList:
    """A run's opportunities: the ranked ones best first, then the rest."""
    run = _run(actor, run_id)
    where = (Opportunity.org_id == actor.org_id, Opportunity.run_id == run.id)
    counted = actor.session.execute(
        select(Opportunity.status, func.count()).where(*where).group_by(Opportunity.status)
    ).all()
    counts = dict.fromkeys(STATUSES, 0)
    for status, number in counted:
        counts[str(status)] = int(number)
    place = case({status: index for index, status in enumerate(STATUSES)}, value=Opportunity.status)
    rows = actor.session.scalars(
        select(Opportunity)
        .where(*where)
        .order_by(place, Opportunity.rank, Opportunity.score.desc(), Opportunity.asin)
    ).all()
    return OpportunityList(
        profile=profile_of(rows[0].profile) if rows else None,
        counts=counts,
        items=[row_of(row) for row in rows],
    )


def get(actor: OrgActor, opportunity_id: UUID) -> OpportunityOut:
    opportunity = actor.session.scalar(
        select(Opportunity).where(
            Opportunity.org_id == actor.org_id, Opportunity.id == opportunity_id
        )
    )
    if opportunity is None:
        raise not_found()
    run = _run(actor, opportunity.run_id)
    mission = actor.session.scalar(
        select(Mission).where(Mission.org_id == actor.org_id, Mission.id == run.mission_id)
    )
    if mission is None:
        raise not_found()
    return OpportunityOut(
        **row_of(opportunity).model_dump(),
        mission_id=mission.id,
        mission_name=mission.name,
        run_attempt=run.attempt,
        profile=profile_of(opportunity.profile),
        detail=opportunity.detail,
        evidence=evidence_of(actor, opportunity.id),
        created_at=opportunity.created_at.astimezone(UTC),
    )


def evidence_of(actor: OrgActor, opportunity_id: UUID) -> list[EvidenceOut]:
    """The evidence of one opportunity, in the order it was gathered."""
    exists = actor.session.scalar(
        select(Opportunity.id).where(
            Opportunity.org_id == actor.org_id, Opportunity.id == opportunity_id
        )
    )
    if exists is None:
        raise not_found()
    rows = actor.session.scalars(
        select(Evidence)
        .where(Evidence.org_id == actor.org_id, Evidence.opportunity_id == opportunity_id)
        .order_by(Evidence.position)
    ).all()
    return [
        EvidenceOut(
            key=row.key,
            label=row.label,
            value=row.value,
            kind=row.kind,
            data_class=row.data_class,
            source=row.source,
            observed_on=row.observed_on,
            method=row.method,
            inputs=[str(item) for item in row.inputs],
        )
        for row in rows
    ]
