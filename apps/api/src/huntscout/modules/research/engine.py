"""The run engine: the only code that changes a run's state, steps, events and queue entry.

Everything a run is lives in PostgreSQL. A worker holds a run by a lease in the queue, does
one step at a time and records each outcome in the same transaction as the work, so a run
can be picked up by another worker at any point without losing or repeating finished work.
"""

import hashlib
import json
import logging
import math
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from huntscout.core.config import Settings
from huntscout.core.db import get_engine, set_org_context
from huntscout.core.errors import AppError
from huntscout.modules.identity import service as identity
from huntscout.modules.identity.policy import Role, at_least
from huntscout.modules.providers import service as sources
from huntscout.modules.research import director, machine, schema
from huntscout.modules.research import steps as work
from huntscout.modules.research.machine import ACTIVE, TERMINAL, WORKING, S, Status
from huntscout.modules.research.models import (
    Approval,
    Event,
    Mission,
    QueueItem,
    Revision,
    Run,
    Step,
)

log = logging.getLogger(__name__)

LEASE = timedelta(seconds=120)
MAX_ATTEMPTS = 4
APPROVAL_LIFETIME = timedelta(days=7)
_MAX_BACKOFF = 60


def now() -> datetime:
    return datetime.now(UTC)


@contextmanager
def tenant_tx(org_id: UUID) -> Iterator[Session]:
    """One transaction with the workspace set, as a request would have."""
    with Session(get_engine(), expire_on_commit=False) as session, session.begin():
        set_org_context(session, org_id)
        yield session


def lock_run(session: Session, org_id: UUID, run_id: UUID) -> Run | None:
    """The run, locked until the transaction ends. Every writer takes this lock first."""
    return session.scalar(
        select(Run)
        .where(Run.org_id == org_id, Run.id == run_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def steps_of(session: Session, run: Run) -> list[Step]:
    return list(
        session.scalars(
            select(Step)
            .where(Step.org_id == run.org_id, Step.run_id == run.id)
            .order_by(Step.position)
            .execution_options(populate_existing=True)
        )
    )


def approvals_of(session: Session, run: Run) -> list[Approval]:
    return list(
        session.scalars(
            select(Approval)
            .where(Approval.org_id == run.org_id, Approval.run_id == run.id)
            .order_by(Approval.created_at, Approval.id)
        )
    )


# --- events and the queue ----------------------------------------------------------------


def emit(session: Session, run: Run, kind: str, payload: dict[str, Any]) -> None:
    """Records an event with the change it reports. The caller holds the run's lock."""
    run.event_seq += 1
    session.add(
        Event(
            org_id=run.org_id,
            run_id=run.id,
            seq=run.event_seq,
            type=kind,
            payload=payload,
            at=now(),
        )
    )


def _enqueue(session: Session, run: Run, at: datetime) -> None:
    session.execute(
        insert(QueueItem)
        .values(run_id=run.id, org_id=run.org_id, available_at=at)
        .on_conflict_do_update(index_elements=["run_id"], set_={"available_at": at})
    )


def sync_queue(session: Session, run: Run) -> None:
    """Puts the run in the queue for when it next has work, or takes it out."""
    status = Status(run.status)
    if status in WORKING:
        _enqueue(session, run, now())
    elif status == S.waiting_provider:
        _enqueue(session, run, run.retry_at or now())
    elif status == S.waiting_approval:
        expires = session.scalar(
            select(func.min(Approval.expires_at)).where(
                Approval.org_id == run.org_id,
                Approval.run_id == run.id,
                Approval.status == "pending",
            )
        )
        _enqueue(session, run, expires or now())
    else:
        session.execute(delete(QueueItem).where(QueueItem.run_id == run.id))


def _set(session: Session, run: Run, to: Status, reason: str) -> None:
    previous = run.status
    run.status = to.value
    run.status_reason = reason[:500]
    run.version += 1
    if to == S.planning and run.started_at is None:
        run.started_at = now()
    if to in TERMINAL:
        run.finished_at = now()
    emit(session, run, "run.status", {"status": to.value, "from": previous, "reason": reason})
    sync_queue(session, run)


def move(session: Session, run: Run, to: Status, reason: str = "") -> None:
    """The only way a run changes state. Refuses a move the state machine does not allow."""
    for status in machine.path(Status(run.status), to):
        _set(session, run, status, reason)


def spent_event(session: Session, run: Run) -> None:
    emit(session, run, "budget.updated", {"spent": run.spent, "budget": run.budget})


# --- steps -------------------------------------------------------------------------------


def _hash(value: object) -> str:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(text.encode()).hexdigest()


def add_steps(session: Session, run: Run, specs: Sequence[director.StepSpec]) -> int:
    """Plans the steps that are not planned already. Returns how many were added."""
    existing = steps_of(session, run)
    keys = {step.idempotency_key for step in existing}
    position = max((step.position for step in existing), default=0)
    added = 0
    for spec in specs:
        input_hash = _hash(spec.input)
        key = _hash([str(run.id), spec.kind, input_hash])
        if key in keys:
            continue
        keys.add(key)
        position += 1
        added += 1
        session.add(
            Step(
                org_id=run.org_id,
                run_id=run.id,
                position=position,
                stage=spec.stage,
                kind=spec.kind,
                title=spec.title[:200],
                critical=spec.critical,
                status="pending",
                input=spec.input,
                input_hash=input_hash,
                idempotency_key=key,
            )
        )
    session.flush()
    return added


def start_run(
    session: Session,
    mission: Mission,
    started_by: UUID,
    *,
    resumed_from: Run | None = None,
    limits: dict[str, Any] | None = None,
) -> Run:
    """A new attempt at the mission, queued. The caller checks that none is under way."""
    attempt = session.scalar(
        select(func.max(Run.attempt)).where(
            Run.org_id == mission.org_id, Run.mission_id == mission.id
        )
    )
    run = Run(
        org_id=mission.org_id,
        mission_id=mission.id,
        attempt=(attempt or 0) + 1,
        resumed_from=None if resumed_from is None else resumed_from.id,
        status=S.queued.value,
        # A change a person approved in the earlier attempt stays in force.
        constraints=mission.constraints if resumed_from is None else resumed_from.constraints,
        budget=schema.budget_for(mission.depth, mission.limits | (limits or {})),
        spent=machine.blank_spent(),
        started_by=started_by,
    )
    session.add(run)
    session.flush()
    emit(session, run, "run.status", {"status": S.queued.value, "from": None, "reason": ""})
    add_steps(session, run, director.first_steps())
    sync_queue(session, run)
    return run


def cancel_steps(session: Session, run: Run) -> None:
    for step in steps_of(session, run):
        if step.status in ("pending", "running"):
            step.status = "cancelled"
            step.finished_at = now()
    for approval in approvals_of(session, run):
        if approval.status == "pending":
            approval.status = "expired"
            approval.note = "The run was cancelled."


def _jitter(step: Step) -> float:
    """A fraction of a second that differs between steps and needs no random source."""
    return int(step.id.hex[:4], 16) / 65535


def _retry_or_fail(
    session: Session,
    run: Run,
    step: Step,
    reason: str,
    *,
    final: bool = False,
    refused: bool = False,
) -> None:
    event = {"step_id": str(step.id), "kind": step.kind, "title": step.title, "reason": reason}
    if not final and step.attempts < MAX_ATTEMPTS:
        delay = min(_MAX_BACKOFF, 2**step.attempts) + _jitter(step)
        step.status = "pending"
        step.started_at = None
        step.available_at = now() + timedelta(seconds=delay)
        emit(session, run, "step.failed", event | {"retry": True, "retry_in": round(delay, 1)})
        return
    step.status = "failed_final"
    step.error = {"reason": reason, "refused": refused}
    step.finished_at = now()
    emit(session, run, "step.failed", event | {"retry": False})
    if step.critical:
        move(session, run, S.failed, f"{step.title}: {reason}"[:500])


def _reuse(session: Session, run: Run, step: Step, handler: work.Handler) -> bool:
    """Takes the result of the same step from an earlier attempt, if it is fresh enough."""
    if run.resumed_from is None or handler.fresh_for is None:
        return False
    earlier = session.scalar(
        select(Step)
        .join(Run, Run.id == Step.run_id)
        .where(
            Step.org_id == run.org_id,
            Run.mission_id == run.mission_id,
            Run.attempt < run.attempt,
            Step.kind == step.kind,
            Step.input_hash == step.input_hash,
            Step.status == "succeeded",
            Step.finished_at >= now() - handler.fresh_for,
        )
        .order_by(Step.finished_at.desc())
        .limit(1)
    )
    if earlier is None:
        return False
    moment = now()
    step.status = "succeeded"
    step.output = earlier.output
    step.reused_from = earlier.id
    step.started_at = step.finished_at = moment
    emit(
        session,
        run,
        "step.completed",
        {
            "step_id": str(step.id),
            "kind": step.kind,
            "title": step.title,
            "summary": (earlier.output or {}).get("summary", ""),
            "reused": True,
        },
    )
    return True


def _pause(session: Session, run: Run, limit: str) -> None:
    name = machine.LIMIT_NAMES[limit]
    ceiling = run.budget[limit]
    shown = f"{math.ceil(ceiling / 60)} minutes" if limit == "seconds" else str(ceiling)
    move(
        session,
        run,
        S.paused,
        f"The limit on {name} was reached ({shown}). Raise it to continue, or cancel the run.",
    )
    emit(session, run, "budget.updated", {"spent": run.spent, "budget": run.budget, "hit": limit})


def _decide(session: Session, run: Run, mission: Mission, steps: list[Step]) -> bool:
    """Asks the director what is next and does it. True when new steps are ready to run."""
    view = director.View(
        run=run,
        mission=mission,
        constraints=schema.Constraints.model_validate(run.constraints),
        steps=steps,
        approvals=approvals_of(session, run),
    )
    action = director.next_action(view)
    if isinstance(action, director.Add):
        if add_steps(session, run, action.steps) == 0:
            move(
                session, run, S.failed, "The plan did not advance. This is a fault in the planner."
            )
            return False
        return True
    if isinstance(action, director.Ask):
        approval = Approval(
            org_id=run.org_id,
            run_id=run.id,
            kind=action.kind,
            title=action.title,
            reason=action.reason,
            proposal=action.proposal,
            evidence=action.evidence,
            status="pending",
            expires_at=now() + APPROVAL_LIFETIME,
        )
        session.add(approval)
        session.flush()
        emit(
            session,
            run,
            "approval.required",
            {"approval_id": str(approval.id), "title": action.title, "reason": action.reason},
        )
        move(session, run, S.waiting_approval, action.title)
        return False
    run.result = action.result
    if Status(run.status) != S.validating:
        move(session, run, S.validating)
    move(session, run, S.completed_partial if action.partial else S.completed, action.reason)
    return False


def _prepare(session: Session, run: Run) -> tuple[UUID | None, bool]:
    """Brings the run up to date and picks the next step.

    Returns the step to execute, if any, and whether there may be more to do straight away.
    """
    status = Status(run.status)
    if status in TERMINAL or status == S.paused:
        sync_queue(session, run)
        return None, False
    if status == S.cancelling:
        cancel_steps(session, run)
        move(session, run, S.cancelled, run.status_reason)
        return None, False
    if status == S.waiting_provider:
        if run.retry_at is not None and run.retry_at > now():
            sync_queue(session, run)
            return None, False
        run.retry_at = None
        move(session, run, S.running, "Asking the data source again.")
    if status == S.waiting_approval:
        waiting = [a for a in approvals_of(session, run) if a.status == "pending"]
        for approval in waiting:
            if approval.expires_at <= now():
                approval.status = "expired"
                emit(
                    session,
                    run,
                    "approval.decided",
                    {"approval_id": str(approval.id), "decision": "expired"},
                )
        if any(a.status == "pending" for a in waiting):
            sync_queue(session, run)
            return None, False
        move(
            session,
            run,
            S.running,
            "A request for approval expired. Continuing within the original constraints.",
        )
    if status == S.queued:
        move(session, run, S.planning)

    mission = session.get(Mission, run.mission_id)
    if mission is None:  # the run goes with its mission; this guards a half-deleted state
        move(session, run, S.failed, "The mission no longer exists.")
        return None, False
    steps = steps_of(session, run)
    for step in steps:
        if step.status == "running":
            # Only one worker holds a run, so a step still marked as running was abandoned.
            _retry_or_fail(session, run, step, "The worker stopped while this step was running.")
            if Status(run.status) in TERMINAL:
                return None, False
    moment = now()
    pending = [step for step in steps if step.status == "pending"]
    if not pending:
        return None, _decide(session, run, mission, steps)
    ready = [s for s in pending if s.available_at is None or s.available_at <= moment]
    if not ready:
        _enqueue(session, run, min(s.available_at for s in pending if s.available_at))
        return None, False

    step = ready[0]
    handler = work.HANDLERS.get(step.kind)
    if handler is None:
        _retry_or_fail(session, run, step, "This kind of step is not known.", final=True)
        return None, Status(run.status) not in TERMINAL
    if _reuse(session, run, step, handler):
        return None, True
    cost = {"steps": 1, "seconds": 1} | handler.estimate()
    limit = machine.exceeded(run.budget, run.spent, cost)
    if limit is not None:
        _pause(session, run, limit)
        return None, False
    run.spent = machine.add(run.spent, cost)
    target = machine.working_status(step.stage)
    if Status(run.status) != target:
        move(session, run, target)
    step.status = "running"
    step.attempts += 1
    step.started_at = moment
    step.available_at = None
    emit(
        session,
        run,
        "step.started",
        {"step_id": str(step.id), "kind": step.kind, "title": step.title, "attempt": step.attempts},
    )
    return step.id, True


# --- the lease ---------------------------------------------------------------------------


def claim(worker: str) -> tuple[UUID, UUID] | None:
    """Takes the next run that has work and no live lease. Returns (org, run)."""
    moment = now()
    with Session(get_engine()) as session, session.begin():
        item = session.scalar(
            select(QueueItem)
            .where(
                QueueItem.available_at <= moment,
                or_(QueueItem.lease_until.is_(None), QueueItem.lease_until < moment),
            )
            .order_by(QueueItem.available_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if item is None:
            return None
        item.lease_owner = worker
        item.lease_until = moment + LEASE
        return item.org_id, item.run_id


def _holds(session: Session, run_id: UUID, worker: str) -> bool:
    """True while this worker still holds the run. Also extends the lease."""
    item = session.get(QueueItem, run_id, with_for_update=True, populate_existing=True)
    if item is None or item.lease_owner != worker:
        return False
    item.lease_until = now() + LEASE
    return True


def release(run_id: UUID, worker: str) -> None:
    with Session(get_engine()) as session, session.begin():
        session.execute(
            update(QueueItem)
            .where(QueueItem.run_id == run_id, QueueItem.lease_owner == worker)
            .values(lease_owner=None, lease_until=None)
        )


# --- doing the work ----------------------------------------------------------------------


class _Lost(Exception):
    """The run was taken over, or changed under us: nothing of this attempt is kept."""


def _classify(exc: Exception) -> work.Fail | work.Retry | work.Wait:
    if isinstance(exc, work.Fail | work.Retry | work.Wait):
        return exc
    if isinstance(exc, AppError):
        kind = sources.failure_kind(exc)
        if kind == "busy":
            return work.Wait(exc.detail)
        if kind == "unavailable":
            return work.Retry(exc.detail)
        return work.Fail(exc.detail, refused=kind == "refused")
    if isinstance(exc, OperationalError):
        return work.Retry("The database could not be reached.")
    # The details stay in the server log; they may hold things a user should not see.
    log.exception("research step failed unexpectedly")
    return work.Fail("An unexpected error stopped this step.")


def _execute(worker: str, org_id: UUID, run_id: UUID, step_id: UUID, settings: Settings) -> bool:
    started = time.monotonic()
    problem: work.Fail | work.Retry | work.Wait
    with sources.counting() as calls:
        try:
            with tenant_tx(org_id) as session:
                run = session.get(Run, run_id)
                step = session.get(Step, step_id)
                mission = None if run is None else session.get(Mission, run.mission_id)
                if run is None or step is None or mission is None:
                    return False
                actor = identity.member_actor(session, org_id, run.started_by)
                if actor is None or not at_least(actor.role, Role.researcher):
                    raise work.Fail(
                        "The member who started this run can no longer do research in this "
                        "workspace."
                    )
                handler = work.HANDLERS[step.kind]
                output = handler.run(
                    work.Context(
                        actor=actor,
                        settings=settings,
                        mission=mission,
                        run=run,
                        step=step,
                        steps=steps_of(session, run),
                        constraints=schema.Constraints.model_validate(run.constraints),
                        today=now().date(),
                    )
                )
                # The outcome is written with the work it describes, under the run's lock.
                locked = lock_run(session, org_id, run_id)
                session.refresh(step)
                if (
                    locked is None
                    or not _holds(session, run_id, worker)
                    or (step.status != "running")
                ):
                    raise _Lost
                elapsed = max(1, math.ceil(time.monotonic() - started))
                step.status = "succeeded"
                step.output = output
                step.error = None
                step.finished_at = now()
                locked.spent = machine.add(
                    locked.spent,
                    {"provider_calls": len(calls) - handler.calls, "seconds": elapsed - 1},
                )
                emit(
                    session,
                    locked,
                    "step.completed",
                    {
                        "step_id": str(step.id),
                        "kind": step.kind,
                        "title": step.title,
                        "summary": output.get("summary", ""),
                    },
                )
                spent_event(session, locked)
                return True
        except _Lost:
            return False
        except Exception as exc:  # every failure of a step is recorded
            problem = _classify(exc)

    elapsed = max(1, math.ceil(time.monotonic() - started))
    with tenant_tx(org_id) as session:
        run = lock_run(session, org_id, run_id)
        step = session.get(Step, step_id)
        if run is None or step is None or step.status != "running":
            return False
        if not _holds(session, run_id, worker):
            return False
        handler = work.HANDLERS[step.kind]
        # Calls that really went out are counted, whatever became of the step.
        run.spent = machine.add(
            run.spent, {"provider_calls": len(calls) - handler.calls, "seconds": elapsed - 1}
        )
        reason = str(problem)
        if isinstance(problem, work.Wait):
            step.status = "pending"
            step.attempts -= 1
            step.started_at = None
            run.retry_at = now() + timedelta(seconds=problem.seconds)
            # The step's turn is given back; it takes one again when it is tried next.
            run.spent = machine.add(run.spent, {"steps": -1})
            move(session, run, S.waiting_provider, reason)
            spent_event(session, run)
            return False
        _retry_or_fail(
            session,
            run,
            step,
            reason,
            final=isinstance(problem, work.Fail),
            refused=isinstance(problem, work.Fail) and problem.refused,
        )
        spent_event(session, run)
        return Status(run.status) in ACTIVE


def advance(worker: str, org_id: UUID, run_id: UUID, settings: Settings) -> bool:
    """Does one piece of work on a run this worker holds. True when more may be done now."""
    with tenant_tx(org_id) as session:
        run = lock_run(session, org_id, run_id)
        if run is None:
            session.execute(delete(QueueItem).where(QueueItem.run_id == run_id))
            return False
        if not _holds(session, run_id, worker):
            return False
        step_id, more = _prepare(session, run)
    if step_id is None:
        return more
    return _execute(worker, org_id, run_id, step_id, settings)


def work_once(worker: str, settings: Settings) -> bool:
    """Takes one run from the queue and works on it until it has to wait. False when idle."""
    held = claim(worker)
    if held is None:
        return False
    org_id, run_id = held
    try:
        while advance(worker, org_id, run_id, settings):
            pass
    finally:
        release(run_id, worker)
    return True


# --- commands from people ----------------------------------------------------------------


def apply_revision(
    session: Session, run: Run, approval: Approval, decided_by: UUID
) -> dict[str, Any]:
    """Applies an approved change to the run's constraints and records it."""
    change: dict[str, Any] = approval.proposal.get("constraints", {})
    after = schema.Constraints.model_validate(run.constraints | change).stored()
    before = {name: run.constraints.get(name) for name in change}
    session.add(
        Revision(
            org_id=run.org_id,
            run_id=run.id,
            before=before,
            after={name: after[name] for name in change},
            reason=approval.reason,
            approval_id=approval.id,
            approved_by=decided_by,
        )
    )
    run.constraints = after
    run.spent = machine.add(run.spent, {"refinements": 1})
    emit(
        session,
        run,
        "strategy.revised",
        {"before": before, "after": {name: after[name] for name in change}},
    )
    return after
