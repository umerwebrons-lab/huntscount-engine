"""A finished run as one document, and as a file a spreadsheet can open.

The report is read from what the run stored: nothing is scored again, so it says exactly
what the run found with the figures it had. It carries its own limits, because a report is
the part of this tool most likely to be read by someone who never saw the screens.

Product titles and brands come from outside. In the file for spreadsheets, a cell that
starts with a character a spreadsheet would read as a formula is written as text.
"""

import csv
import io
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import case, select

from huntscout.core.errors import AppError, not_found
from huntscout.modules.compliance import rules as compliance
from huntscout.modules.identity.deps import OrgActor
from huntscout.modules.research import opportunities
from huntscout.modules.research.machine import Status
from huntscout.modules.research.models import Mission, Opportunity, Run

SCHEMA_VERSION: Literal[1] = 1
# A report is written from a run that finished with results, whole or partial.
READY = (Status.completed, Status.completed_partial)
_FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


class ReportDoubt(BaseModel):
    severity: str
    text: str


class ReportItem(BaseModel):
    id: UUID
    rank: int | None
    asin: str
    title: str
    brand: str
    category: str
    status: str
    score: str
    score_low: str
    score_high: str
    confidence: str | None
    band: str | None
    verdict: str | None
    price: str | None
    monthly_units: str | None
    # The most one unit may cost to land, and what sets that limit.
    ceiling: str | None
    binding: str | None
    headroom: str | None
    unit_profit: str | None
    first_order_cost: str | None
    findings: list[str]
    # The kinds of product whose rules its name or category matched.
    rules: list[str]
    doubts: list[ReportDoubt]
    # The dimensions that could not be scored for lack of evidence.
    unknown: list[str]
    # For a result that is not ranked: why.
    reason: str | None


class ReportMission(BaseModel):
    id: UUID
    name: str
    depth: str


class ReportRun(BaseModel):
    id: UUID
    attempt: int
    status: str
    summary: str
    started_at: datetime | None
    finished_at: datetime | None


class ReportOut(BaseModel):
    schema_version: Literal[1]
    generated_at: datetime
    mission: ReportMission
    run: ReportRun
    constraints: dict[str, Any]
    # The planning figures the sums used, and which of them were defaults.
    plan: dict[str, Any] | None
    profile: opportunities.ProfileOut | None
    counts: dict[str, int]
    notes: list[str]
    failures: list[str]
    ranked: list[ReportItem]
    not_ranked: list[ReportItem]
    # What this report is not. Always present.
    limits: list[str]


def _rule_limits(checked: dict[str, Any] | None) -> list[str]:
    """What the rule check is and is not, for the rule set the run used."""
    rule_set = compliance.RULE_SETS.get(str((checked or {}).get("rule_set", "")))
    if rule_set is None:
        return [
            "No check of product rules, safety requirements, patents or trade marks has been "
            "made. Check them before ordering."
        ]
    return [
        "Product rules are checked by comparing words in a product's name and category with "
        f"{len(rule_set.rules)} rules written from regulators' own pages. A match is a prompt "
        "to read the page. A product that is not flagged is not cleared.",
        "The rule check has nothing on: " + "; ".join(gap.named for gap in rule_set.gaps) + ". "
        "Check them before ordering.",
    ]


def _limits(profile: opportunities.ProfileOut | None, checked: dict[str, Any] | None) -> list[str]:
    limits = [
        "Sales and revenue are estimates from the tools the figures were imported from. "
        "Nobody outside Amazon can count another seller's sales.",
        "The highest landed cost is a limit worked out from the price, the fees and the "
        "plan. It is not a quote: no supplier has been asked.",
        "Fees come from the workspace's reference tables on the day of the run. Tables "
        "marked as drafts have not been confirmed against Amazon's own pages.",
        *_rule_limits(checked),
        "Each result describes one listing, not a market: what one seller achieves, not "
        "what a newcomer would.",
    ]
    if profile is not None and not profile.calibrated:
        limits.append(
            f"Scores use the profile {profile.version}. Its weights and curves are judgement: "
            "they have not been checked against what products went on to earn."
        )
    return limits


def _item(row: Opportunity) -> ReportItem:
    shown = opportunities.row_of(row)
    detail = row.detail
    economics: dict[str, Any] = detail.get("economics") or {}
    feasible = bool(economics.get("feasible"))
    critique: dict[str, Any] = detail.get("critique") or {}
    return ReportItem(
        id=row.id,
        rank=shown.rank,
        asin=shown.asin,
        title=shown.title,
        brand=shown.brand,
        category=shown.category,
        status=shown.status,
        score=shown.score,
        score_low=shown.score_low,
        score_high=shown.score_high,
        confidence=shown.confidence,
        band=shown.band,
        verdict=shown.verdict,
        price=shown.price,
        monthly_units=shown.monthly_units,
        ceiling=shown.ceiling,
        binding=economics.get("binding") if feasible else None,
        headroom=economics.get("headroom") if feasible else None,
        unit_profit=economics.get("unit_profit") if feasible else None,
        first_order_cost=economics.get("first_order_cost") if feasible else None,
        findings=[str(finding.get("text", "")) for finding in detail.get("findings", [])],
        rules=[
            str(rule.get("label", ""))
            for rule in (detail.get("compliance") or {}).get("matched", [])
        ],
        doubts=[
            ReportDoubt(severity=str(doubt.get("severity", "")), text=str(doubt.get("text", "")))
            for doubt in critique.get("doubts", [])
        ],
        unknown=[
            str(dimension.get("label", ""))
            for dimension in detail.get("dimensions", [])
            if dimension.get("points") is None
        ],
        reason=shown.reason,
    )


def build(actor: OrgActor, run_id: UUID) -> ReportOut:
    run = actor.session.scalar(select(Run).where(Run.org_id == actor.org_id, Run.id == run_id))
    if run is None:
        raise not_found()
    mission = actor.session.scalar(
        select(Mission).where(Mission.org_id == actor.org_id, Mission.id == run.mission_id)
    )
    if mission is None:
        raise not_found()
    if Status(run.status) not in READY:
        raise AppError(
            409,
            "report_not_ready",
            "A report is written once the run has finished with results.",
        )
    place = case(
        {status: index for index, status in enumerate(opportunities.STATUSES)},
        value=Opportunity.status,
    )
    rows = actor.session.scalars(
        select(Opportunity)
        .where(Opportunity.org_id == actor.org_id, Opportunity.run_id == run.id)
        .order_by(place, Opportunity.rank, Opportunity.score.desc(), Opportunity.asin)
    ).all()
    counts = dict.fromkeys(opportunities.STATUSES, 0)
    for row in rows:
        counts[row.status] += 1
    profile = opportunities.profile_of(rows[0].profile) if rows else None
    result: dict[str, Any] = run.result or {}
    items = [_item(row) for row in rows]
    return ReportOut(
        schema_version=SCHEMA_VERSION,
        generated_at=datetime.now(UTC),
        mission=ReportMission(id=mission.id, name=mission.name, depth=mission.depth),
        run=ReportRun(
            id=run.id,
            attempt=run.attempt,
            status=run.status,
            summary=str(result.get("summary") or run.status_reason),
            started_at=None if run.started_at is None else run.started_at.astimezone(UTC),
            finished_at=None if run.finished_at is None else run.finished_at.astimezone(UTC),
        ),
        constraints=run.constraints,
        plan=rows[0].detail.get("plan") if rows else None,
        profile=profile,
        counts=counts,
        notes=[str(note) for note in result.get("notes", [])],
        failures=[str(failure) for failure in result.get("failures", [])],
        ranked=[item for item in items if item.status == "ranked"],
        not_ranked=[item for item in items if item.status != "ranked"],
        limits=_limits(profile, rows[0].detail.get("compliance") if rows else None),
    )


# --- the file for spreadsheets -------------------------------------------------------------

COLUMNS = (
    "Rank",
    "Status",
    "ASIN",
    "Title",
    "Brand",
    "Category",
    "Score",
    "Score, lowest",
    "Score, highest",
    "Confidence",
    "Confidence band",
    "Evidence",
    "Price",
    "Units a month (estimate)",
    "Highest landed cost",
    "Limit set by",
    "Profit a unit at that cost",
    "Cost of a first order",
    "Doubts",
    "Rules that may apply",
    "Not scored for lack of evidence",
    "Why it is not ranked",
)
_STATUS_WORDS = {
    "ranked": "Ranked",
    "insufficient_evidence": "Needs more evidence",
    "excluded": "Left out",
    "blocked": "Blocked",
}
_VERDICT_WORDS = {"holds": "Holds up", "weak": "Thin evidence"}


def safe_cell(value: object) -> str:
    """A cell as text a spreadsheet will not run: a leading =, +, - or @ is made literal."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_STARTS) else text


def as_csv(report: ReportOut) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(COLUMNS)
    for item in (*report.ranked, *report.not_ranked):
        writer.writerow(
            safe_cell(value)
            for value in (
                item.rank,
                _STATUS_WORDS.get(item.status, item.status),
                item.asin,
                item.title,
                item.brand,
                item.category,
                item.score if item.status == "ranked" else None,
                item.score_low if item.status == "ranked" else None,
                item.score_high if item.status == "ranked" else None,
                item.confidence if item.status == "ranked" else None,
                item.band if item.status == "ranked" else None,
                _VERDICT_WORDS.get(item.verdict or "", ""),
                item.price,
                item.monthly_units,
                item.ceiling,
                item.binding,
                item.unit_profit,
                item.first_order_cost,
                len(item.doubts),
                "; ".join(item.rules),
                "; ".join(item.unknown),
                item.reason,
            )
        )
    # A byte order mark, so that a spreadsheet reads the file as UTF-8.
    return "\ufeff" + out.getvalue()


def filename(report: ReportOut) -> str:
    day = (report.run.finished_at or report.generated_at).date().isoformat()
    return f"hunt-scout-report-{day}-{str(report.run.id)[:8]}.csv"
