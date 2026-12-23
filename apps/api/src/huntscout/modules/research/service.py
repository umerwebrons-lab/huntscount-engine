"""Missions and runs as the API sees them: create, estimate, read, cancel, resume, approve."""

from datetime import UTC, datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from huntscout.core.errors import AppError, not_found
from huntscout.modules.catalog import service as catalog
from huntscout.modules.identity import service as identity
from huntscout.modules.identity.deps import OrgActor
from huntscout.modules.research import engine, kind, opportunities, schema, screen
from huntscout.modules.research import steps as work
from huntscout.modules.research.machine import TERMINAL, S, Status
from huntscout.modules.research.models import Approval, Event, Mission, Revision, Run, Step

MAX_MISSIONS_LISTED = 100
# Up to this many products are scored for the estimate, before anything is started.
PREVIEW_LIMIT = 300
MAX_EVENTS = 500


def _utc(moment: datetime | None) -> datetime | None:
    return None if moment is None else moment.astimezone(UTC)


# --- what the API returns ----------------------------------------------------------------


class RunSummary(BaseModel):
    id: UUID
    attempt: int
    status: Status
    status_reason: str
    created_at: datetime
    finished_at: datetime | None


class MissionOut(BaseModel):
    id: UUID
    name: str
    depth: schema.Depth
    spend_cap_usd: str
    constraints: dict[str, Any]
    limits: dict[str, Any]
    created_at: datetime
    # Newest first.
    runs: list[RunSummary]


class StepOut(BaseModel):
    id: UUID
    position: int
    stage: str
    kind: str
    title: str
    critical: bool
    status: str
    attempts: int
    reused: bool
    output: dict[str, Any] | None
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None


class ApprovalOut(BaseModel):
    id: UUID
    kind: str
    title: str
    reason: str
    proposal: dict[str, Any]
    evidence: dict[str, Any]
    status: str
    note: str
    expires_at: datetime
    decided_at: datetime | None
    created_at: datetime


class RevisionOut(BaseModel):
    before: dict[str, Any]
    after: dict[str, Any]
    reason: str
    approved: bool
    created_at: datetime


class RunOut(BaseModel):
    id: UUID
    mission_id: UUID
    mission_name: str
    depth: schema.Depth
    attempt: int
    resumed_from: UUID | None
    # True when this is the mission's newest attempt.
    latest: bool
    status: Status
    status_reason: str
    constraints: dict[str, Any]
    budget: dict[str, Any]
    spent: dict[str, Any]
    result: dict[str, Any] | None
    version: int
    # The number of the newest event, for a client that wants to listen from here on.
    last_seq: int
    retry_at: datetime | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    steps: list[StepOut]
    approvals: list[ApprovalOut]
    revisions: list[RevisionOut]


class EventOut(BaseModel):
    seq: int
    type: str
    at: datetime
    payload: dict[str, Any]


def _summary(run: Run) -> RunSummary:
    return RunSummary(
        id=run.id,
        attempt=run.attempt,
        status=Status(run.status),
        status_reason=run.status_reason,
        created_at=run.created_at.astimezone(UTC),
        finished_at=_utc(run.finished_at),
    )


def _mission_out(actor: OrgActor, mission: Mission) -> MissionOut:
    runs = actor.session.scalars(
        select(Run)
        .where(Run.org_id == actor.org_id, Run.mission_id == mission.id)
        .order_by(Run.attempt.desc())
    )
    return MissionOut(
        id=mission.id,
        name=mission.name,
        depth=mission.depth,
        spend_cap_usd=f"{mission.spend_cap_usd:.2f}",
        constraints=mission.constraints,
        limits=mission.limits,
        created_at=mission.created_at.astimezone(UTC),
        runs=[_summary(run) for run in runs],
    )


def _run_out(actor: OrgActor, run: Run) -> RunOut:
    session = actor.session
    mission = session.get(Mission, run.mission_id)
    if mission is None:
        raise not_found()
    newest = session.scalar(
        select(func.max(Run.attempt)).where(
            Run.org_id == actor.org_id, Run.mission_id == run.mission_id
        )
    )
    revisions = session.scalars(
        select(Revision)
        .where(Revision.org_id == actor.org_id, Revision.run_id == run.id)
        .order_by(Revision.created_at, Revision.id)
    )
    return RunOut(
        id=run.id,
        mission_id=run.mission_id,
        mission_name=mission.name,
        depth=mission.depth,
        attempt=run.attempt,
        resumed_from=run.resumed_from,
        latest=run.attempt == newest,
        status=Status(run.status),
        status_reason=run.status_reason,
        constraints=run.constraints,
        budget=run.budget,
        spent=run.spent,
        result=run.result,
        version=run.version,
        last_seq=run.event_seq,
        retry_at=_utc(run.retry_at),
        created_at=run.created_at.astimezone(UTC),
        started_at=_utc(run.started_at),
        finished_at=_utc(run.finished_at),
        steps=[
            StepOut(
                id=step.id,
                position=step.position,
                stage=step.stage,
                kind=step.kind,
                title=step.title,
                critical=step.critical,
                status=step.status,
                attempts=step.attempts,
                reused=step.reused_from is not None,
                output=step.output,
                error=None if step.error is None else str(step.error.get("reason", "")),
                started_at=_utc(step.started_at),
                finished_at=_utc(step.finished_at),
            )
            for step in engine.steps_of(session, run)
        ],
        approvals=[
            ApprovalOut(
                id=a.id,
                kind=a.kind,
                title=a.title,
                reason=a.reason,
                proposal=a.proposal,
                evidence=a.evidence,
                status=a.status,
                note=a.note,
                expires_at=a.expires_at.astimezone(UTC),
                decided_at=_utc(a.decided_at),
                created_at=a.created_at.astimezone(UTC),
            )
            for a in engine.approvals_of(session, run)
        ],
        revisions=[
            RevisionOut(
                before=r.before,
                after=r.after,
                reason=r.reason,
                approved=r.approved_by is not None,
                created_at=r.created_at.astimezone(UTC),
            )
            for r in revisions
        ],
    )


# --- estimate ----------------------------------------------------------------------------


class Range(BaseModel):
    low: int
    high: int


class StageOut(BaseModel):
    title: str
    detail: str


class BlockedKind(BaseModel):
    key: str
    label: str
    count: int


class RankingPreview(BaseModel):
    """What scoring would say about the products that fit today."""

    # None when there are too many products to score before the mission runs.
    counts: dict[str, int] | None
    # What stops anything from being ranked, in words. Empty when nothing does.
    blocked_by: list[str]
    # Planning figures the mission leaves to their defaults.
    defaults: list[str]
    profile: str
    calibrated: bool
    # Regulated kinds of product that would be blocked, with how many products each holds.
    # None when there are too many products to score before the mission runs.
    blocked_kinds: list[BlockedKind] | None


class EstimateOut(BaseModel):
    # Reasons the mission cannot start as it is. Empty when it can.
    blockers: list[str]
    notes: list[str]
    catalog_total: int
    # How many products fit the categories and price band today.
    candidates_now: int
    rejected: dict[str, int]
    reasons: dict[str, str]
    stages: list[StageOut]
    ranking: RankingPreview
    steps: Range
    provider_calls: Range
    seconds: Range
    # Nothing a mission does today is charged for.
    cost_usd: str
    budget: dict[str, Any]


def estimate(actor: OrgActor, body: schema.MissionIn) -> EstimateOut:
    """What a mission would do with the workspace as it is now. Starts nothing."""
    budget = schema.budget_for(body.depth, body.limits.model_dump())
    depth = schema.DEPTHS[body.depth]
    found = work.survey(actor, body.depth, body.constraints, int(budget["provider_calls"]))
    total = int(found["catalog"]["total"])
    products = catalog.everything(actor, work.CATALOG_LIMIT)
    screened = screen.screen(work.items(products), body.constraints)
    due = len(screen.reading_order(screened.passed, catalog.today()))

    words = len(found["search_words"])
    calls_left = int(budget["provider_calls"])
    searches = min(words, calls_left)
    calls_left -= searches
    adds = min(words * depth.add_items, calls_left // 2)
    calls_left -= adds * 2
    reads = min(depth.read_items, due + adds, calls_left // 2) if found["read_amazon"] else 0
    calls_left -= reads * 2
    fitting = {item.asin for item in screened.passed}
    kinds = work.recall_words(p for p in products if p.asin in fitting)
    lookups = min(len(kinds), depth.recall_searches, calls_left) if found["recalls"] else 0
    calls_left -= lookups
    named = [words for words in kinds if kind.names_an_article(words)]
    readings = min(len(named), depth.interest_lookups, calls_left // 2) if found["interest"] else 0

    stages = [StageOut(title="Plan", detail="Check the catalog and the connected sources.")]
    if searches:
        stages.append(
            StageOut(
                title="Discover",
                detail=f"Search Amazon's catalog for {searches} sets of words and add up to "
                f"{adds} new items.",
            )
        )
    stages.append(
        StageOut(
            title="Screen",
            detail=f"{len(screened.passed)} of {total} products fit the categories and price "
            "band today.",
        )
    )
    if reads:
        stages.append(
            StageOut(
                title="Refresh",
                detail=f"Read up to {reads} products from Amazon again: old or incomplete "
                "figures first.",
            )
        )
    if lookups:
        stages.append(
            StageOut(
                title="Recalls",
                detail=f"Search the published recalls for {lookups} "
                f"{'kind' if lookups == 1 else 'kinds'} of product.",
            )
        )
    if readings:
        stages.append(
            StageOut(
                title="Interest",
                detail=f"Read three years of public interest in {readings} "
                f"{'kind' if readings == 1 else 'kinds'} of product.",
            )
        )
    setting = work.setting_of(body.constraints, catalog.today())
    stops: list[str] = []
    if body.constraints.fulfilment != "FBA":
        stops.append("Fees are worked out for Fulfilment by Amazon only.")
    elif found["fee_tables_missing"]:
        stops.append(
            f"No {' or '.join(found['fee_tables_missing'])} table is in force. Import the fee "
            "tables under Reference data."
        )
    counts: dict[str, int] | None = None
    regulated: list[BlockedKind] | None = None
    if len(screened.passed) <= PREVIEW_LIMIT:
        analysed, _, _ = work.analyse_products(
            actor, [item.asin for item in screened.passed], body.constraints, catalog.today()
        )
        _, _, counts = opportunities.keep(analysed)
        regulated = [BlockedKind(**kind) for kind in opportunities.blocked_kinds(analysed)]
    preview = RankingPreview(
        counts=counts,
        blocked_kinds=regulated,
        blocked_by=stops,
        defaults=sorted(setting.defaults),
        profile=setting.profile.version,
        calibrated=setting.profile.calibrated,
    )
    if counts is None:
        scoring = "Score the products that fit and rank those with enough evidence."
    else:
        scoring = (
            f"{counts['ranked']} of {len(screened.passed)} products that fit have enough "
            "evidence to be ranked today."
        )
    stages.append(StageOut(title="Score", detail=scoring))
    stages.append(
        StageOut(title="Challenge", detail="Look for reasons each result could be wrong.")
    )
    stages.append(StageOut(title="Check", detail="Check the results and write the summary."))

    blockers = [work.EMPTY] if total == 0 and not words else []
    fixed = 5  # plan, screen, analyse, challenge, wrap up
    low = fixed
    high = fixed + searches + adds + reads + lookups + readings
    high += 1 if budget["refinements"] else 0
    calls_high = searches + 2 * (adds + reads + readings) + lookups
    # A source is asked at most 30 times a minute; beyond that the run waits.
    waits = (calls_high // 30) * 60
    return EstimateOut(
        blockers=blockers,
        notes=found["notes"],
        catalog_total=total,
        candidates_now=len(screened.passed),
        rejected=screened.rejected,
        reasons=screen.REASONS,
        stages=stages,
        ranking=preview,
        steps=Range(low=low, high=min(high, int(budget["steps"]))),
        provider_calls=Range(low=0, high=calls_high),
        seconds=Range(low=low, high=high * 3 + waits),
        cost_usd="0.00",
        budget=budget,
    )


# --- missions ----------------------------------------------------------------------------


def _mission(actor: OrgActor, mission_id: UUID) -> Mission:
    mission = actor.session.scalar(
        select(Mission).where(Mission.org_id == actor.org_id, Mission.id == mission_id)
    )
    if mission is None:
        raise not_found()
    return mission


def create_mission(actor: OrgActor, body: schema.MissionIn, key: str | None) -> MissionOut:
    """Stores the mission and queues its first run. The same key again returns the first."""
    session = actor.session
    if key is not None:
        earlier = session.scalar(
            select(Mission).where(Mission.org_id == actor.org_id, Mission.idempotency_key == key)
        )
        if earlier is not None:
            return _mission_out(actor, earlier)
    blockers = estimate(actor, body).blockers
    if blockers:
        raise AppError(409, "mission_blocked", blockers[0])
    mission = Mission(
        org_id=actor.org_id,
        name=body.name,
        depth=body.depth,
        constraints=body.constraints.stored(),
        constraints_version=schema.CONSTRAINTS_VERSION,
        limits=body.limits.model_dump(exclude_none=True),
        spend_cap_usd=body.spend_cap_usd,
        idempotency_key=key,
        created_by=actor.user.id,
    )
    try:
        with session.begin_nested():
            session.add(mission)
    except IntegrityError as exc:  # two requests with the same key at the same moment
        raise AppError(409, "mission_exists", "This mission was already started.") from exc
    run = engine.start_run(session, mission, actor.user.id)
    identity.audit(
        session,
        actor.org_id,
        actor.user.id,
        "mission.started",
        str(mission.id),
        {"name": mission.name, "depth": mission.depth, "run": str(run.id)},
    )
    session.refresh(mission)
    return _mission_out(actor, mission)


def list_missions(actor: OrgActor) -> list[MissionOut]:
    missions = actor.session.scalars(
        select(Mission)
        .where(Mission.org_id == actor.org_id)
        .order_by(Mission.created_at.desc(), Mission.id)
        .limit(MAX_MISSIONS_LISTED)
    ).all()
    return [_mission_out(actor, mission) for mission in missions]


def get_mission(actor: OrgActor, mission_id: UUID) -> MissionOut:
    return _mission_out(actor, _mission(actor, mission_id))


def delete_mission(actor: OrgActor, mission_id: UUID) -> None:
    mission = _mission(actor, mission_id)
    active = actor.session.scalar(
        select(Run.id).where(
            Run.org_id == actor.org_id,
            Run.mission_id == mission.id,
            Run.status.not_in([status.value for status in TERMINAL]),
        )
    )
    if active is not None:
        raise AppError(409, "run_active", "Cancel the run before deleting the mission.")
    identity.audit(
        actor.session,
        actor.org_id,
        actor.user.id,
        "mission.deleted",
        str(mission.id),
        {"name": mission.name},
    )
    actor.session.delete(mission)


# --- runs --------------------------------------------------------------------------------


def _locked(actor: OrgActor, run_id: UUID) -> Run:
    run = engine.lock_run(actor.session, actor.org_id, run_id)
    if run is None:
        raise not_found()
    return run


def get_run(actor: OrgActor, run_id: UUID) -> RunOut:
    run = actor.session.scalar(select(Run).where(Run.org_id == actor.org_id, Run.id == run_id))
    if run is None:
        raise not_found()
    return _run_out(actor, run)


def events_after(org_id: UUID, run_id: UUID, after: int) -> tuple[list[EventOut], bool]:
    """Events newer than `after`, oldest first, and whether the run has finished.

    Opens its own short transaction: a stream of events must not hold one open.
    """
    with engine.tenant_tx(org_id) as session:
        status = session.scalar(select(Run.status).where(Run.org_id == org_id, Run.id == run_id))
        if status is None:
            return [], True
        rows = session.scalars(
            select(Event)
            .where(Event.org_id == org_id, Event.run_id == run_id, Event.seq > after)
            .order_by(Event.seq)
            .limit(MAX_EVENTS)
        ).all()
        events = [
            EventOut(seq=e.seq, type=e.type, at=e.at.astimezone(UTC), payload=e.payload)
            for e in rows
        ]
        return events, Status(status) in TERMINAL and len(events) < MAX_EVENTS


def _who(actor: OrgActor) -> str:
    return actor.user.name or actor.user.email


def cancel(actor: OrgActor, run_id: UUID) -> RunOut:
    """Stops the run. Finished work, and what it found, is kept."""
    session = actor.session
    run = _locked(actor, run_id)
    status = Status(run.status)
    if status in TERMINAL:
        raise AppError(409, "run_finished", "This run has already finished.")
    if status != S.cancelling:
        reason = f"Cancelled by {_who(actor)}."
        identity.audit(session, actor.org_id, actor.user.id, "run.cancelled", str(run.id))
        if status == S.queued:
            engine.cancel_steps(session, run)
            engine.move(session, run, S.cancelled, reason)
        else:
            engine.move(session, run, S.cancelling, reason)
            busy = any(step.status == "running" for step in engine.steps_of(session, run))
            if not busy:
                # No step is under way, so there is nothing for a worker to finish first.
                engine.cancel_steps(session, run)
                engine.move(session, run, S.cancelled, reason)
    return _run_out(actor, run)


class ResumeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limits: schema.Limits = schema.Limits()


def _new_attempt(actor: OrgActor, run: Run, limits: schema.Limits) -> Run:
    session = actor.session
    mission = _mission(actor, run.mission_id)
    newest = session.scalar(
        select(func.max(Run.attempt)).where(
            Run.org_id == actor.org_id, Run.mission_id == mission.id
        )
    )
    if run.attempt != newest:
        raise AppError(409, "not_latest", "Only the newest attempt of a mission can be resumed.")
    fresh = engine.start_run(
        session,
        mission,
        actor.user.id,
        resumed_from=run,
        limits=limits.model_dump(exclude_none=True),
    )
    identity.audit(
        session,
        actor.org_id,
        actor.user.id,
        "run.resumed",
        str(fresh.id),
        {"from": str(run.id), "attempt": fresh.attempt},
    )
    return fresh


def resume(actor: OrgActor, run_id: UUID, body: ResumeIn) -> RunOut:
    """Continues a paused run with higher limits, or starts a new attempt of a stopped one.

    A new attempt takes over the results of steps that succeeded before and are still fresh.
    """
    session = actor.session
    run = _locked(actor, run_id)
    status = Status(run.status)
    if status == S.paused:
        budget = dict(run.budget)
        raised = body.limits.model_dump(exclude_none=True)
        if "minutes" in raised:
            raised["seconds"] = raised.pop("minutes") * 60
        for name, value in raised.items():
            if value < int(budget[name]):
                raise AppError(
                    409, "limit_lowered", "A limit can be raised on a paused run, not lowered."
                )
            budget[name] = value
        run.budget = budget
        identity.audit(
            session, actor.org_id, actor.user.id, "run.resumed", str(run.id), {"limits": raised}
        )
        engine.move(session, run, S.running, f"Resumed by {_who(actor)}.")
        engine.spent_event(session, run)
        return _run_out(actor, run)
    if status in (S.failed, S.cancelled, S.completed_partial):
        return _run_out(actor, _new_attempt(actor, run, body.limits))
    raise AppError(409, "not_resumable", "Only a paused or stopped run can be resumed.")


def retry_step(actor: OrgActor, step_id: UUID) -> RunOut:
    """Tries a failed step again, in a new attempt that keeps everything that succeeded.

    What depends on the step is worked out again, which is why this is a new attempt.
    """
    step = actor.session.scalar(select(Step).where(Step.org_id == actor.org_id, Step.id == step_id))
    if step is None:
        raise not_found()
    run = _locked(actor, step.run_id)
    if step.status != "failed_final":
        raise AppError(409, "step_not_failed", "Only a step that failed can be tried again.")
    if Status(run.status) not in (S.failed, S.completed_partial):
        raise AppError(409, "run_active", "Wait for the run to finish, then try the step again.")
    return _run_out(actor, _new_attempt(actor, run, schema.Limits()))


class DecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    note: Annotated[str, Field(max_length=500)] = ""


def decide(actor: OrgActor, run_id: UUID, approval_id: UUID, body: DecisionIn) -> RunOut:
    """Records a person's answer to a proposed change, and lets the run continue."""
    session = actor.session
    run = _locked(actor, run_id)
    approval = session.scalar(
        select(Approval).where(
            Approval.org_id == actor.org_id, Approval.run_id == run.id, Approval.id == approval_id
        )
    )
    if approval is None:
        raise not_found()
    if approval.status != "pending" or Status(run.status) != S.waiting_approval:
        raise AppError(409, "already_decided", "This request has already been answered.")
    if approval.expires_at <= engine.now():
        raise AppError(409, "approval_expired", "This request has expired.")
    approved = body.decision == "approve"
    approval.status = "approved" if approved else "rejected"
    approval.decided_by = actor.user.id
    approval.decided_at = engine.now()
    approval.note = body.note.strip()
    if approved:
        engine.apply_revision(session, run, approval, actor.user.id)
    engine.emit(
        session,
        run,
        "approval.decided",
        {"approval_id": str(approval.id), "decision": approval.status},
    )
    identity.audit(
        session,
        actor.org_id,
        actor.user.id,
        f"approval.{approval.status}",
        str(approval.id),
        {"run": str(run.id), "kind": approval.kind},
    )
    session.flush()
    still_waiting = any(a.status == "pending" for a in engine.approvals_of(session, run))
    if not still_waiting:
        who = _who(actor)
        engine.move(
            session,
            run,
            S.running,
            f"{approval.title} Approved by {who}." if approved else f"Declined by {who}.",
        )
    return _run_out(actor, run)
