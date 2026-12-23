"""Research missions: start one, follow its run, and steer it."""

import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from huntscout.modules.identity.deps import OrgActor, require_role
from huntscout.modules.identity.policy import Role
from huntscout.modules.research import opportunities, report, schema, service

router = APIRouter(prefix="/api/v1")

Viewer = Depends(require_role(Role.viewer))
Researcher = Depends(require_role(Role.researcher))
IdempotencyKey = Annotated[
    str | None, Header(min_length=8, max_length=80, pattern=r"^[A-Za-z0-9._:-]+$")
]

# A stream is closed after this long; the client connects again from where it stopped,
# which also checks again that it may still read the run.
STREAM_SECONDS = 600.0
POLL_SECONDS = 1.0
HEARTBEAT_SECONDS = 15.0


@router.post("/missions/estimate", response_model=service.EstimateOut)
def estimate_mission(body: schema.MissionIn, actor: OrgActor = Researcher) -> service.EstimateOut:
    """What the mission would do with the workspace as it is. Starts nothing."""
    return service.estimate(actor, body)


@router.post("/missions", response_model=service.MissionOut, status_code=201)
def create_mission(
    body: schema.MissionIn,
    actor: OrgActor = Researcher,
    idempotency_key: IdempotencyKey = None,
) -> service.MissionOut:
    return service.create_mission(actor, body, idempotency_key)


@router.get("/missions", response_model=list[service.MissionOut])
def list_missions(actor: OrgActor = Viewer) -> list[service.MissionOut]:
    return service.list_missions(actor)


@router.get("/missions/{mission_id}", response_model=service.MissionOut)
def get_mission(mission_id: UUID, actor: OrgActor = Viewer) -> service.MissionOut:
    return service.get_mission(actor, mission_id)


@router.delete("/missions/{mission_id}", status_code=204)
def delete_mission(mission_id: UUID, actor: OrgActor = Researcher) -> Response:
    service.delete_mission(actor, mission_id)
    return Response(status_code=204)


@router.get("/runs/{run_id}", response_model=service.RunOut)
def get_run(run_id: UUID, actor: OrgActor = Viewer) -> service.RunOut:
    return service.get_run(actor, run_id)


def _frame(run_id: UUID, event: service.EventOut) -> str:
    data = json.dumps(
        {
            "run_id": str(run_id),
            "seq": event.seq,
            "at": event.at.isoformat().replace("+00:00", "Z"),
            "payload": event.payload,
        },
        separators=(",", ":"),
    )
    return f"id: {event.seq}\nevent: {event.type}\ndata: {data}\n\n"


@router.get(
    "/runs/{run_id}/events",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
def run_events(
    run_id: UUID,
    request: Request,
    actor: OrgActor = Viewer,
    after: Annotated[int | None, Query(ge=0)] = None,
    last_event_id: Annotated[str | None, Header(max_length=12)] = None,
) -> StreamingResponse:
    """The run's events as they happen (Server-Sent Events).

    Each event carries its number as the id. A client that reconnects sends the last number
    it saw in `Last-Event-ID` (or `?after=`) and misses nothing.
    """
    service.get_run(actor, run_id)  # 404 for a run in another workspace
    start = after
    if start is None:
        start = int(last_event_id) if last_event_id and last_event_id.isdigit() else 0
    org_id = actor.org_id

    async def stream() -> AsyncIterator[str]:
        cursor = start
        opened = beat = time.monotonic()
        yield "retry: 2000\n\n"
        while True:
            events, finished = await run_in_threadpool(service.events_after, org_id, run_id, cursor)
            for event in events:
                cursor = event.seq
                yield _frame(run_id, event)
            if finished:
                # Tells the client that nothing more will come, so it does not reconnect.
                yield "event: end\ndata: {}\n\n"
                return
            moment = time.monotonic()
            if moment - opened >= STREAM_SECONDS or await request.is_disconnected():
                return
            if moment - beat >= HEARTBEAT_SECONDS:
                beat = moment
                yield ": keep-alive\n\n"
            await asyncio.sleep(POLL_SECONDS)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/runs/{run_id}/opportunities", response_model=opportunities.OpportunityList)
def list_opportunities(run_id: UUID, actor: OrgActor = Viewer) -> opportunities.OpportunityList:
    """What the run found: the ranked results best first, then the ones not ranked."""
    return opportunities.list_for_run(actor, run_id)


@router.get("/opportunities/{opportunity_id}", response_model=opportunities.OpportunityOut)
def get_opportunity(opportunity_id: UUID, actor: OrgActor = Viewer) -> opportunities.OpportunityOut:
    return opportunities.get(actor, opportunity_id)


@router.get(
    "/opportunities/{opportunity_id}/evidence", response_model=list[opportunities.EvidenceOut]
)
def get_evidence(opportunity_id: UUID, actor: OrgActor = Viewer) -> list[opportunities.EvidenceOut]:
    return opportunities.evidence_of(actor, opportunity_id)


@router.get("/runs/{run_id}/report", response_model=report.ReportOut)
def get_report(run_id: UUID, actor: OrgActor = Viewer) -> report.ReportOut:
    """A finished run as one document: results, the case against each, and its limits."""
    return report.build(actor, run_id)


@router.get("/runs/{run_id}/report.csv", response_class=Response)
def get_report_file(run_id: UUID, actor: OrgActor = Viewer) -> Response:
    """The same results as a file for a spreadsheet, one row for each product."""
    found = report.build(actor, run_id)
    return Response(
        content=report.as_csv(found),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{report.filename(found)}"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/runs/{run_id}/cancel", response_model=service.RunOut)
def cancel_run(run_id: UUID, actor: OrgActor = Researcher) -> service.RunOut:
    return service.cancel(actor, run_id)


@router.post("/runs/{run_id}/resume", response_model=service.RunOut)
def resume_run(
    run_id: UUID, body: service.ResumeIn | None = None, actor: OrgActor = Researcher
) -> service.RunOut:
    """A paused run continues, with higher limits if given. A stopped one starts a new
    attempt, whose id is in the answer."""
    return service.resume(actor, run_id, body or service.ResumeIn())


@router.post("/steps/{step_id}/retry", response_model=service.RunOut)
def retry_step(step_id: UUID, actor: OrgActor = Researcher) -> service.RunOut:
    return service.retry_step(actor, step_id)


@router.post("/runs/{run_id}/approvals/{approval_id}", response_model=service.RunOut)
def decide_approval(
    run_id: UUID, approval_id: UUID, body: service.DecisionIn, actor: OrgActor = Researcher
) -> service.RunOut:
    return service.decide(actor, run_id, approval_id, body)
