from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from huntscout.core.orm import Base


class Mission(Base):
    """What the user asked for: constraints, depth and limits. Never changed once created."""

    __tablename__ = "research_missions"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    name: Mapped[str]
    depth: Mapped[str]
    constraints: Mapped[dict[str, Any]]
    constraints_version: Mapped[int] = mapped_column(default=1)
    limits: Mapped[dict[str, Any]] = mapped_column(default=dict)
    spend_cap_usd: Mapped[Decimal] = mapped_column(default=Decimal(0))
    idempotency_key: Mapped[str | None]
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Run(Base):
    """One attempt at a mission. Its state lives here, not in a worker's memory."""

    __tablename__ = "research_runs"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    mission_id: Mapped[UUID] = mapped_column(ForeignKey("research_missions.id"))
    attempt: Mapped[int]
    resumed_from: Mapped[UUID | None] = mapped_column(ForeignKey("research_runs.id"))
    status: Mapped[str]
    status_reason: Mapped[str] = mapped_column(default="")
    constraints: Mapped[dict[str, Any]]
    budget: Mapped[dict[str, Any]]
    spent: Mapped[dict[str, Any]]
    result: Mapped[dict[str, Any] | None]
    version: Mapped[int] = mapped_column(default=1)
    event_seq: Mapped[int] = mapped_column(default=0)
    retry_at: Mapped[datetime | None]
    started_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]


class Step(Base):
    __tablename__ = "run_steps"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    run_id: Mapped[UUID] = mapped_column(ForeignKey("research_runs.id"))
    position: Mapped[int]
    stage: Mapped[str]
    kind: Mapped[str]
    title: Mapped[str]
    critical: Mapped[bool]
    status: Mapped[str] = mapped_column(default="pending")
    input: Mapped[dict[str, Any]]
    input_hash: Mapped[str]
    idempotency_key: Mapped[str]
    output: Mapped[dict[str, Any] | None]
    error: Mapped[dict[str, Any] | None]
    attempts: Mapped[int] = mapped_column(default=0)
    reused_from: Mapped[UUID | None]
    available_at: Mapped[datetime | None]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Event(Base):
    """Something that happened in a run. Written with the change it reports, never altered."""

    __tablename__ = "run_events"
    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    run_id: Mapped[UUID] = mapped_column(ForeignKey("research_runs.id"), primary_key=True)
    seq: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str]
    payload: Mapped[dict[str, Any]]
    at: Mapped[datetime]


class Approval(Base):
    """A change the director may not make alone, waiting for a person's answer."""

    __tablename__ = "run_approvals"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    run_id: Mapped[UUID] = mapped_column(ForeignKey("research_runs.id"))
    kind: Mapped[str]
    title: Mapped[str]
    reason: Mapped[str]
    proposal: Mapped[dict[str, Any]]
    evidence: Mapped[dict[str, Any]]
    status: Mapped[str] = mapped_column(default="pending")
    decided_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None]
    note: Mapped[str] = mapped_column(default="")
    expires_at: Mapped[datetime]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Revision(Base):
    __tablename__ = "strategy_revisions"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    run_id: Mapped[UUID] = mapped_column(ForeignKey("research_runs.id"))
    before: Mapped[dict[str, Any]]
    after: Mapped[dict[str, Any]]
    reason: Mapped[str]
    approval_id: Mapped[UUID | None] = mapped_column(ForeignKey("run_approvals.id"))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class QueueItem(Base):
    """A run that has work to do, and the worker holding it for the moment."""

    __tablename__ = "run_queue"
    run_id: Mapped[UUID] = mapped_column(ForeignKey("research_runs.id"), primary_key=True)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    available_at: Mapped[datetime]
    lease_owner: Mapped[str | None]
    lease_until: Mapped[datetime | None]


class Opportunity(Base):
    """One product a run judged: its score, its range, and everything behind them."""

    __tablename__ = "opportunities"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    run_id: Mapped[UUID] = mapped_column(ForeignKey("research_runs.id"))
    asin: Mapped[str]
    title: Mapped[str] = mapped_column(default="")
    brand: Mapped[str] = mapped_column(default="")
    category: Mapped[str] = mapped_column(default="")
    status: Mapped[str]
    rank: Mapped[int | None]
    score: Mapped[Decimal]
    score_low: Mapped[Decimal]
    score_high: Mapped[Decimal]
    known_weight: Mapped[Decimal]
    confidence: Mapped[Decimal | None]
    band: Mapped[str | None]
    rank_value: Mapped[Decimal | None]
    profile: Mapped[str]
    verdict: Mapped[str | None]
    detail: Mapped[dict[str, Any]]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Evidence(Base):
    """One value an opportunity rests on, with where it came from and when it was true."""

    __tablename__ = "evidence"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    org_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    run_id: Mapped[UUID] = mapped_column(ForeignKey("research_runs.id"))
    opportunity_id: Mapped[UUID] = mapped_column(ForeignKey("opportunities.id"))
    position: Mapped[int]
    key: Mapped[str]
    label: Mapped[str]
    value: Mapped[str]
    kind: Mapped[str]
    data_class: Mapped[str]
    source: Mapped[str]
    observed_on: Mapped[date | None]
    method: Mapped[str] = mapped_column(default="")
    inputs: Mapped[list[Any]] = mapped_column(default=list)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
