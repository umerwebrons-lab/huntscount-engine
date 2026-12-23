"""Research missions: the state machine, the worker, limits, approvals, and what survives a crash.

The worker is driven by hand here, one run at a time, so every test is deterministic.
"""

import json
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from huntscout.core.config import get_settings
from huntscout.modules.providers import http
from huntscout.modules.research import (
    director,
    engine,
    machine,
    router,
    schema,
    screen,
    worker,
)
from huntscout.modules.research import steps as work
from huntscout.modules.research.machine import S

from .conftest import APP_URL
from .test_amazon import Amazon, connect

API = "/api/v1"
DAY = datetime.now(UTC).date().isoformat()
FILE = (
    "ASIN,Product Name,Category,Price\n"
    "B0RES00001,Garlic Press,Kitchen & Dining,19.99\n"
    "B0RES00002,Spatula Set,Kitchen & Dining,24.50\n"
    "B0RES00003,Cutting Board,Kitchen & Dining,34.00\n"
    "B0RES00004,Chef Knife,Kitchen & Dining,62.00\n"
    "B0RES00005,Dog Leash,Pet Supplies,22.00\n"
    "B0RES00006,Mystery Item,Kitchen & Dining,\n"
    "B0RES00007,Mini Whisk,Kitchen & Dining,9.00\n"
    "B0RES00008,Peeler,Kitchen & Dining,14.50\n"
)
MAPPING = {"asin": "ASIN", "title": "Product Name", "category": "Category", "price": "Price"}
CONSTRAINTS = {
    "capital_usd": "15000",
    "target_margin_after_ads": "0.18",
    "price_min": "18",
    "price_max": "60",
    "categories_include": ["Kitchen & Dining"],
}


def mission(**changes):
    body = {"name": "Kitchen under 15k", "depth": "quick", "constraints": dict(CONSTRAINTS)}
    constraints = changes.pop("constraints", {})
    body["constraints"].update(constraints)
    body.update(changes)
    return body


@pytest.fixture
def team(client, register):
    owner, researcher, viewer = (
        register(f"{name}@example.com") for name in ("olive", "rita", "vera")
    )
    org = owner.create_org("Research")
    researcher.join(owner, org, "researcher")
    viewer.join(owner, org, "viewer")
    return client, org, owner, researcher, viewer


@pytest.fixture
def stocked(team):
    """A team whose catalog holds the eight products of FILE."""
    client, org, _, researcher, _ = team
    response = client.post(
        f"{API}/imports",
        json={
            "filename": "products.csv",
            "content": FILE,
            "mapping": MAPPING,
            "source_label": "Tool export",
            "observed_on": DAY,
        },
        headers=researcher.headers(org),
    )
    assert response.status_code == 201, response.text
    return team


class Clock:
    """Stands in for the engine's clock, so that waiting can be skipped."""

    def __init__(self) -> None:
        self.offset = timedelta(0)

    def __call__(self) -> datetime:
        return datetime.now(UTC) + self.offset

    def advance(self, **amount: float) -> None:
        self.offset += timedelta(**amount)


@pytest.fixture
def clock(monkeypatch):
    stand_in = Clock()
    monkeypatch.setattr(engine, "now", stand_in)
    return stand_in


@pytest.fixture
def amazon(offline):
    stand_in = Amazon()
    http.transport = httpx.MockTransport(stand_in)
    return stand_in


def drive(worker="w1"):
    """Works the queue until nothing is ready, as a worker would."""
    for _ in range(200):
        if not engine.work_once(worker, get_settings()):
            return
    raise AssertionError("the queue never emptied")


def start(client, account, org, body=None, key=None):
    headers = account.headers(org) | ({"Idempotency-Key": key} if key else {})
    response = client.post(f"{API}/missions", json=body or mission(), headers=headers)
    assert response.status_code == 201, response.text
    created = response.json()
    return created, created["runs"][0]["id"]


def run_of(client, account, org, run_id):
    response = client.get(f"{API}/runs/{run_id}", headers=account.headers(org))
    assert response.status_code == 200, response.text
    return response.json()


def kinds(run, status="succeeded"):
    return [step["kind"] for step in run["steps"] if step["status"] == status]


def events(client, account, org, run_id, headers=None):
    response = client.get(
        f"{API}/runs/{run_id}/events", headers=account.headers(org) | (headers or {})
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    found = []
    for frame in response.text.split("\n\n"):
        lines = dict(line.split(": ", 1) for line in frame.splitlines() if ": " in line)
        if "event" in lines:
            found.append((lines["event"], lines.get("id"), json.loads(lines["data"])))
    return found


def prepare(worker, org_id, run_id):
    """The first half of a worker's turn: bring the run up to date and pick a step."""
    with engine.tenant_tx(org_id) as session:
        run = engine.lock_run(session, org_id, run_id)
        assert engine._holds(session, run_id, worker)
        step_id, _ = engine._prepare(session, run)
    return step_id


def hold(worker):
    """Claims the next run and prepares its next step, then stops: a worker about to work."""
    held = engine.claim(worker)
    assert held is not None
    return (*held, prepare(worker, *held))


# --- the state machine and limits (pure) ---------------------------------------------------


def test_the_state_machine_allows_the_documented_moves_and_no_others():
    allowed = {
        S.queued: {S.planning, S.cancelled},
        S.planning: {S.running, S.failed, S.cancelling},
        S.running: {
            S.waiting_approval,
            S.waiting_provider,
            S.paused,
            S.validating,
            S.failed,
            S.cancelling,
        },
        S.waiting_approval: {S.running, S.cancelling},
        S.waiting_provider: {S.running, S.cancelling},
        S.paused: {S.running, S.cancelling},
        S.validating: {S.running, S.completed, S.completed_partial, S.failed, S.cancelling},
        S.cancelling: {S.cancelled},
    }
    for current in machine.Status:
        for to in machine.Status:
            assert machine.can(current, to) == (to in allowed.get(current, set())), (current, to)
    for finished in machine.TERMINAL:
        assert not any(machine.can(finished, to) for to in machine.Status)


def test_planning_and_validating_pause_or_wait_by_way_of_running():
    assert machine.path(S.planning, S.paused) == [S.running, S.paused]
    assert machine.path(S.validating, S.waiting_provider) == [S.running, S.waiting_provider]
    assert machine.path(S.running, S.paused) == [S.paused]
    with pytest.raises(ValueError, match="cannot go"):
        machine.path(S.completed, S.running)
    with pytest.raises(ValueError, match="cannot go"):
        machine.path(S.queued, S.paused)


def test_a_limit_is_passed_only_when_spending_would_exceed_it():
    budget = {"steps": 3, "provider_calls": 4, "refinements": 1, "seconds": 60}
    spent = machine.blank_spent() | {"steps": 2, "provider_calls": 2}
    assert machine.exceeded(budget, spent, {"steps": 1, "provider_calls": 2}) is None
    assert machine.exceeded(budget, spent, {"steps": 2}) == "steps"
    assert machine.exceeded(budget, spent, {"steps": 1, "provider_calls": 3}) == "provider_calls"
    assert machine.add(spent, {"provider_calls": -5, "seconds": 7}) == spent | {
        "provider_calls": 0,
        "seconds": 7,
    }


# --- constraints ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "change,message",
    [
        ({"price_min": "60", "price_max": "18"}, "lowest price must be below"),
        ({"categories_exclude": ["kitchen & dining"]}, "both included and excluded"),
        ({"sourcing": "countries"}, "name at least one country"),
        ({"sourcing_countries": ["CN"]}, "only used when sourcing is set to countries"),
        ({"capital_usd": "0"}, "greater than 0"),
        ({"target_margin_after_ads": "1"}, "less than 1"),
        ({"capital_usd": 15000.5}, "send numbers as strings"),
        ({"keywords": ["<script>"]}, "should match pattern"),
        ({"surprise": 1}, "Extra inputs are not permitted"),
    ],
)
def test_constraints_that_make_no_sense_are_refused(change, message):
    with pytest.raises(ValidationError, match=message):
        schema.Constraints.model_validate(CONSTRAINTS | change)


def test_constraints_are_tidied_and_stored_with_money_as_text():
    found = schema.Constraints.model_validate(
        CONSTRAINTS
        | {"categories_include": [" Kitchen  &  Dining ", "kitchen & dining"], "keywords": []}
    )
    assert found.categories_include == ["Kitchen & Dining"]
    stored = found.stored()
    assert (stored["capital_usd"], stored["price_min"]) == ("15000", "18")
    assert stored["target_margin_after_ads"] == "0.18"
    assert schema.Constraints.model_validate(stored) == found


def test_each_depth_has_its_limits_and_the_user_can_set_their_own():
    assert schema.budget_for("quick", {})["provider_calls"] == 0
    assert schema.budget_for("standard", {}) == {
        "steps": 60,
        "provider_calls": 40,
        "refinements": 1,
        "seconds": 900,
        "usd": "0.00",
        "model_tokens": 0,
    }
    chosen = schema.budget_for("deep", {"provider_calls": 10, "minutes": 5, "steps": 30})
    assert (chosen["provider_calls"], chosen["seconds"], chosen["steps"]) == (10, 300, 30)


# --- the screen (pure) -----------------------------------------------------------------------


def item(asin, category="Kitchen & Dining", price="25", on=None, measured=True):
    return screen.Item(
        asin=asin,
        title=asin,
        category=category,
        price=None if price is None else Decimal(price),
        observed_on=on,
        measured=measured,
    )


def test_a_category_matches_whole_or_as_one_level_of_a_path():
    assert screen.in_category("Home & Kitchen > Kitchen & Dining", ["kitchen & dining"])
    assert screen.in_category("Kitchen & Dining", ["Kitchen & Dining"])
    assert not screen.in_category("Kitchen & Dining Sets", ["Kitchen & Dining"])
    assert not screen.in_category("", ["Kitchen & Dining"])


def test_the_screen_gives_one_reason_for_every_product_left_out():
    constraints = schema.Constraints.model_validate(CONSTRAINTS | {"categories_exclude": ["Toys"]})
    found = screen.screen(
        [
            item("A"),
            item("B", price=None),
            item("C", price="10"),
            item("D", price="70"),
            item("E", category="Toys"),
            item("F", category="Garden"),
            item("G", price="14"),
        ],
        constraints,
    )
    assert [i.asin for i in found.passed] == ["A"]
    assert found.rejected == {
        "no_price": 1,
        "excluded_category": 1,
        "not_in_categories": 1,
        "below_price": 2,
        "above_price": 1,
    }
    # A band a quarter wider on each side (13.50 to 75.00) would take in G and D, not C.
    assert found.near == screen.Near(2, Decimal("13.50"), Decimal("75.00"))


def test_products_with_old_or_incomplete_figures_are_read_first():
    today = datetime.now(UTC).date()
    old, fresh = today - timedelta(days=8), today - timedelta(days=7)
    found = screen.reading_order(
        [
            item("FRESH", on=fresh),
            item("OLD", on=old),
            item("NEVER", on=None),
            item("UNMEASURED", on=today, measured=False),
        ],
        today,
    )
    assert found == ["UNMEASURED", "NEVER", "OLD"]


# --- estimate and creation -------------------------------------------------------------------


def test_an_estimate_says_what_would_happen_and_starts_nothing(stocked):
    client, org, _, researcher, viewer = stocked
    response = client.post(
        f"{API}/missions/estimate", json=mission(), headers=researcher.headers(org)
    )
    assert response.status_code == 200, response.text
    found = response.json()
    assert found["blockers"] == []
    assert (found["catalog_total"], found["candidates_now"]) == (8, 3)
    assert found["rejected"] == {
        "no_price": 1,
        "not_in_categories": 1,
        "below_price": 2,
        "above_price": 1,
    }
    assert [stage["title"] for stage in found["stages"]] == [
        "Plan",
        "Screen",
        "Score",
        "Challenge",
        "Check",
    ]
    assert found["steps"] == {"low": 5, "high": 5}
    assert found["provider_calls"] == {"low": 0, "high": 0}
    assert found["cost_usd"] == "0.00"
    assert client.get(f"{API}/missions", headers=researcher.headers(org)).json() == []
    denied = client.post(f"{API}/missions/estimate", json=mission(), headers=viewer.headers(org))
    assert denied.status_code == 403


def test_a_mission_cannot_start_on_an_empty_catalog(team):
    client, org, _, researcher, _ = team
    found = client.post(
        f"{API}/missions/estimate", json=mission(), headers=researcher.headers(org)
    ).json()
    assert len(found["blockers"]) == 1 and "no products" in found["blockers"][0]
    refused = client.post(f"{API}/missions", json=mission(), headers=researcher.headers(org))
    assert refused.status_code == 409
    assert refused.json()["code"] == "mission_blocked"


def test_a_bad_mission_is_refused_with_the_field_named(stocked):
    client, org, _, researcher, _ = stocked
    for change in ({"price_min": "90"}, {"capital_usd": 100.5}, {"risk_tolerance": "reckless"}):
        response = client.post(
            f"{API}/missions", json=mission(constraints=change), headers=researcher.headers(org)
        )
        assert response.status_code == 422, change
    response = client.post(
        f"{API}/missions", json=mission(depth="bottomless"), headers=researcher.headers(org)
    )
    assert response.status_code == 422
    assert client.get(f"{API}/missions", headers=researcher.headers(org)).json() == []


def test_the_same_idempotency_key_starts_one_mission(stocked):
    client, org, _, researcher, _ = stocked
    first, run_id = start(client, researcher, org, key="form-0001-abcdef")
    again, same_run = start(client, researcher, org, key="form-0001-abcdef")
    assert (again["id"], same_run) == (first["id"], run_id)
    other, _ = start(client, researcher, org, key="form-0002-abcdef")
    assert other["id"] != first["id"]
    assert len(client.get(f"{API}/missions", headers=researcher.headers(org)).json()) == 2


# --- a run from start to finish --------------------------------------------------------------


def test_a_run_plans_screens_checks_and_completes(stocked):
    client, org, _, researcher, viewer = stocked
    created, run_id = start(client, researcher, org)
    queued = run_of(client, viewer, org, run_id)
    assert (queued["status"], queued["attempt"], queued["latest"]) == ("queued", 1, True)
    assert [(s["kind"], s["status"]) for s in queued["steps"]] == [("plan", "pending")]

    drive()
    run = run_of(client, viewer, org, run_id)
    assert run["status"] == "completed"
    assert kinds(run) == ["plan", "screen", "analyse", "challenge", "wrap_up"]
    assert [s["stage"] for s in run["steps"]] == [
        "plan",
        "screen",
        "analyse",
        "validate",
        "validate",
    ]
    # The file has prices only: every product that fits is listed, and none can be ranked.
    assert run["result"]["summary"] == (
        "3 products fit your constraints. None could be ranked: each one says what is missing."
    )
    assert run["result"]["ranking"]["counts"] == {
        "ranked": 0,
        "insufficient_evidence": 3,
        "excluded": 0,
        "blocked": 0,
    }
    assert [c["asin"] for c in run["result"]["candidates"]] == [
        "B0RES00003",
        "B0RES00001",
        "B0RES00002",
    ]
    assert (
        run["result"]["candidates"][1] | {"title": "Garlic Press", "price": "19.99"}
        == (run["result"]["candidates"][1])
    )
    assert run["result"]["counts"] == {
        "screened": 8,
        "candidates": 3,
        "added": 0,
        "read": 0,
        "recall_searches": 0,
        "interest_lookups": 0,
    }
    assert run["result"]["failures"] == []
    # Five steps, nothing asked of any data source, and no money.
    assert run["spent"]["steps"] == 5
    assert run["spent"]["provider_calls"] == 0
    assert run["spent"]["usd"] == "0.00"
    assert run["started_at"] and run["finished_at"]

    seen = events(client, viewer, org, run_id)
    assert [int(number) for _, number, _ in seen[:-1]] == list(range(1, len(seen)))
    assert seen[-1][0] == "end"
    statuses = [data["payload"]["status"] for kind, _, data in seen if kind == "run.status"]
    assert statuses == ["queued", "planning", "running", "validating", "completed"]
    assert [kind for kind, _, _ in seen].count("step.completed") == 5
    assert run["last_seq"] == len(seen) - 1

    listed = client.get(f"{API}/missions", headers=viewer.headers(org)).json()
    assert listed[0]["id"] == created["id"]
    assert listed[0]["runs"][0]["status"] == "completed"


def test_the_plan_step_reports_the_workspace_as_it_is(stocked):
    client, org, _, researcher, _ = stocked
    _, run_id = start(client, researcher, org, mission(depth="standard"))
    drive()
    run = run_of(client, researcher, org, run_id)
    plan = run["steps"][0]["output"]
    assert plan["summary"] == (
        "8 products in the catalog, 7 with a price. Amazon account: not connected."
    )
    facts = {fact["label"]: fact["value"] for fact in plan["facts"]}
    assert facts["With size and weight"] == "0"
    assert facts["Amazon account"] == "Not connected"
    # The run says plainly what it could not do, and still completes.
    assert any("not connected" in note for note in run["result"]["notes"])
    assert any("older than 7 days, or no size and weight" in n for n in run["result"]["notes"])
    assert run["status"] == "completed"


def test_events_resume_after_the_last_one_seen(stocked, monkeypatch):
    client, org, _, researcher, _ = stocked
    _, run_id = start(client, researcher, org)
    # A run that is still going: the stream gives what there is and stays open. Here it is
    # closed at once, as it would be after ten minutes.
    monkeypatch.setattr(router, "STREAM_SECONDS", 0.0)
    early = events(client, researcher, org, run_id)
    assert [kind for kind, _, _ in early] == ["run.status"]
    drive()
    everything = events(client, researcher, org, run_id)
    later = events(client, researcher, org, run_id, {"Last-Event-ID": "4"})
    assert later == everything[4:]
    assert later[0][1] == "5"
    by_query = client.get(
        f"{API}/runs/{run_id}/events?after=4", headers=researcher.headers(org)
    ).text
    assert by_query.count("\nevent: ") == len(later)
    caught_up = events(client, researcher, org, run_id, {"Last-Event-ID": "9999"})
    assert [kind for kind, _, _ in caught_up] == ["end"]


def test_the_background_worker_finishes_a_run_on_its_own(stocked):
    client, org, _, researcher, _ = stocked
    stop = worker.start_inline(get_settings())
    try:
        _, run_id = start(client, researcher, org)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            run = run_of(client, researcher, org, run_id)
            if run["status"] == "completed":
                break
            time.sleep(0.1)
    finally:
        stop()
    assert run["status"] == "completed"
    assert kinds(run) == ["plan", "screen", "analyse", "challenge", "wrap_up"]
    # Stopped: a run started now waits in the queue.
    _, later = start(client, researcher, org)
    time.sleep(0.3)
    assert run_of(client, researcher, org, later)["status"] == "queued"


# --- roles and deletion ----------------------------------------------------------------------


def test_a_viewer_follows_a_run_but_cannot_steer_it(stocked):
    client, org, _, researcher, viewer = stocked
    created, run_id = start(client, researcher, org)
    as_viewer = viewer.headers(org)
    assert client.get(f"{API}/missions/{created['id']}", headers=as_viewer).status_code == 200
    assert client.get(f"{API}/runs/{run_id}", headers=as_viewer).status_code == 200
    for method, path, body in (
        ("POST", "/missions", mission()),
        ("POST", f"/runs/{run_id}/cancel", None),
        ("POST", f"/runs/{run_id}/resume", None),
        ("DELETE", f"/missions/{created['id']}", None),
    ):
        response = client.request(method, API + path, json=body, headers=as_viewer)
        assert response.status_code == 403, path


def test_a_mission_is_deleted_with_its_runs_once_none_is_under_way(stocked, admin_engine):
    client, org, _, researcher, _ = stocked
    created, run_id = start(client, researcher, org)
    url = f"{API}/missions/{created['id']}"
    refused = client.delete(url, headers=researcher.headers(org))
    assert (refused.status_code, refused.json()["code"]) == (409, "run_active")
    drive()
    assert client.delete(url, headers=researcher.headers(org)).status_code == 204
    assert client.get(url, headers=researcher.headers(org)).status_code == 404
    assert client.get(f"{API}/runs/{run_id}", headers=researcher.headers(org)).status_code == 404
    with admin_engine.connect() as conn:
        for table in (
            "research_runs",
            "run_steps",
            "run_events",
            "run_queue",
            "opportunities",
            "evidence",
        ):
            assert conn.execute(text(f"select count(*) from {table}")).scalar_one() == 0


# --- cancel ----------------------------------------------------------------------------------


def test_a_queued_run_is_cancelled_at_once(stocked):
    client, org, _, researcher, _ = stocked
    _, run_id = start(client, researcher, org)
    response = client.post(f"{API}/runs/{run_id}/cancel", headers=researcher.headers(org))
    assert response.status_code == 200, response.text
    run = response.json()
    assert (run["status"], run["status_reason"]) == ("cancelled", "Cancelled by rita.")
    assert [s["status"] for s in run["steps"]] == ["cancelled"]
    drive()  # nothing is left in the queue for a worker
    assert run_of(client, researcher, org, run_id)["status"] == "cancelled"
    again = client.post(f"{API}/runs/{run_id}/cancel", headers=researcher.headers(org))
    assert (again.status_code, again.json()["code"]) == (409, "run_finished")


def test_cancelling_a_run_keeps_the_work_already_done(stocked):
    client, org, _, researcher, _ = stocked
    _, run_id = start(client, researcher, org)
    # A worker does the first step and is about to do the second.
    held = engine.claim("w1")
    assert engine.advance("w1", *held, get_settings())
    # The director plans the screen; on the next turn the worker starts it.
    assert prepare("w1", *held) is None
    step_id = prepare("w1", *held)
    assert step_id is not None

    # The step is under way, so the run waits for the worker: it is "cancelling".
    response = client.post(f"{API}/runs/{run_id}/cancel", headers=researcher.headers(org))
    assert response.json()["status"] == "cancelling"
    # The worker finishes its step, then sees the request and stops.
    assert engine._execute("w1", *held, step_id, get_settings())
    assert not engine.advance("w1", *held, get_settings())
    engine.release(held[1], "w1")

    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "cancelled"
    assert [(s["kind"], s["status"]) for s in run["steps"]] == [
        ("plan", "succeeded"),
        ("screen", "succeeded"),
    ]
    assert run["steps"][1]["output"]["data"]["passed"] == 3


# --- limits ----------------------------------------------------------------------------------


def test_a_run_pauses_at_a_limit_and_continues_when_it_is_raised(stocked):
    client, org, _, researcher, _ = stocked
    _, run_id = start(client, researcher, org, mission(limits={"steps": 2}))
    drive()
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "paused"
    assert run["status_reason"] == (
        "The limit on steps was reached (2). Raise it to continue, or cancel the run."
    )
    assert kinds(run) == ["plan", "screen"]
    assert kinds(run, "pending") == ["analyse"]
    assert run["spent"]["steps"] == 2

    resume = f"{API}/runs/{run_id}/resume"
    lowered = client.post(resume, json={"limits": {"steps": 1}}, headers=researcher.headers(org))
    assert (lowered.status_code, lowered.json()["code"]) == (409, "limit_lowered")
    raised = client.post(resume, json={"limits": {"steps": 10}}, headers=researcher.headers(org))
    assert raised.status_code == 200, raised.text
    assert (raised.json()["status"], raised.json()["budget"]["steps"]) == ("running", 10)
    drive()
    run = run_of(client, researcher, org, run_id)
    assert (run["status"], run["attempt"]) == ("completed", 1)
    assert run["spent"]["steps"] == 5


def test_a_paused_run_can_be_cancelled_without_a_worker(stocked):
    client, org, _, researcher, _ = stocked
    _, run_id = start(client, researcher, org, mission(limits={"steps": 1}))
    drive()
    assert run_of(client, researcher, org, run_id)["status"] == "paused"
    run = client.post(f"{API}/runs/{run_id}/cancel", headers=researcher.headers(org)).json()
    assert run["status"] == "cancelled"
    assert [s["status"] for s in run["steps"]] == ["succeeded", "cancelled"]


# --- approvals -------------------------------------------------------------------------------

NARROW = {"price_min": "20", "price_max": "30"}


def waiting(client, researcher, org):
    _, run_id = start(client, researcher, org, mission(depth="standard", constraints=NARROW))
    drive()
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "waiting_approval"
    return run_id, run


def test_too_few_results_bring_a_proposal_that_a_person_must_answer(stocked):
    client, org, _, researcher, viewer = stocked
    run_id, run = waiting(client, researcher, org)
    (approval,) = run["approvals"]
    assert approval["status"] == "pending"
    assert approval["title"] == "Widen the price band?"
    assert approval["reason"] == (
        "1 of 8 products fit the price band of $20 to $30. "
        "2 more would fit a band of $15.00 to $37.50."
    )
    assert approval["proposal"] == {"constraints": {"price_min": "15.00", "price_max": "37.50"}}
    assert approval["evidence"]["would_add"] == 2
    url = f"{API}/runs/{run_id}/approvals/{approval['id']}"
    denied = client.post(url, json={"decision": "approve"}, headers=viewer.headers(org))
    assert denied.status_code == 403
    drive()  # the run does nothing more until someone answers
    assert run_of(client, researcher, org, run_id)["status"] == "waiting_approval"


def test_an_approved_change_is_recorded_and_the_catalog_is_screened_again(stocked):
    client, org, _, researcher, _ = stocked
    run_id, run = waiting(client, researcher, org)
    url = f"{API}/runs/{run_id}/approvals/{run['approvals'][0]['id']}"
    answered = client.post(
        url, json={"decision": "approve", "note": "Fine"}, headers=researcher.headers(org)
    )
    assert answered.status_code == 200, answered.text
    assert answered.json()["status"] == "running"
    again = client.post(url, json={"decision": "reject"}, headers=researcher.headers(org))
    assert (again.status_code, again.json()["code"]) == (409, "already_decided")
    drive()

    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "completed"
    assert (run["constraints"]["price_min"], run["constraints"]["price_max"]) == (
        "15.00",
        "37.50",
    )
    assert run["revisions"] == [
        {
            "before": {"price_min": "20", "price_max": "30"},
            "after": {"price_min": "15.00", "price_max": "37.50"},
            "reason": run["approvals"][0]["reason"],
            "approved": True,
            "created_at": run["revisions"][0]["created_at"],
        }
    ]
    assert (run["approvals"][0]["status"], run["approvals"][0]["note"]) == ("approved", "Fine")
    assert kinds(run) == ["plan", "screen", "screen", "analyse", "challenge", "wrap_up"]
    assert run["result"]["counts"]["candidates"] == 3
    assert run["spent"]["refinements"] == 1
    # The mission itself keeps what the user first asked for.
    listed = client.get(f"{API}/missions", headers=researcher.headers(org)).json()
    assert listed[0]["constraints"]["price_min"] == "20"
    kinds_seen = [kind for kind, _, _ in events(client, researcher, org, run_id)]
    assert {"approval.required", "approval.decided", "strategy.revised"} <= set(kinds_seen)
    audit = client.get(f"{API}/audit-log", headers=researcher.headers(org))
    if audit.status_code == 200:
        assert "approval.approved" in [entry["action"] for entry in audit.json()]


def test_a_declined_change_leaves_the_constraints_alone(stocked):
    client, org, _, researcher, _ = stocked
    run_id, run = waiting(client, researcher, org)
    url = f"{API}/runs/{run_id}/approvals/{run['approvals'][0]['id']}"
    answered = client.post(url, json={"decision": "reject"}, headers=researcher.headers(org))
    assert answered.status_code == 200, answered.text
    drive()
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "completed"
    assert run["constraints"]["price_min"] == "20"
    assert run["revisions"] == []
    assert run["result"]["counts"]["candidates"] == 1
    # It was asked once and is not asked again.
    assert len(run["approvals"]) == 1 and run["approvals"][0]["status"] == "rejected"


def test_an_unanswered_proposal_expires_and_the_run_finishes_as_first_asked(stocked, clock):
    client, org, _, researcher, _ = stocked
    run_id, run = waiting(client, researcher, org)
    clock.advance(days=6, hours=23)
    drive()
    assert run_of(client, researcher, org, run_id)["status"] == "waiting_approval"
    clock.advance(hours=2)
    late = client.post(
        f"{API}/runs/{run_id}/approvals/{run['approvals'][0]['id']}",
        json={"decision": "approve"},
        headers=researcher.headers(org),
    )
    assert (late.status_code, late.json()["code"]) == (409, "approval_expired")
    drive()
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "completed"
    assert run["approvals"][0]["status"] == "expired"
    assert run["constraints"]["price_min"] == "20"
    assert run["result"]["counts"]["candidates"] == 1


def test_a_quick_mission_never_stops_to_ask(stocked):
    client, org, _, researcher, _ = stocked
    _, run_id = start(client, researcher, org, mission(constraints=NARROW))
    drive()
    run = run_of(client, researcher, org, run_id)
    assert (run["status"], run["approvals"]) == ("completed", [])
    assert run["result"]["counts"]["candidates"] == 1


# --- what survives a fault -------------------------------------------------------------------


def test_a_step_abandoned_by_a_stopped_worker_is_done_again_by_another(stocked, clock):
    client, org, _, researcher, _ = stocked
    _, run_id = start(client, researcher, org)
    _, _, step_id = hold("w1")
    assert step_id is not None
    assert run_of(client, researcher, org, run_id)["steps"][0]["status"] == "running"
    # While the lease is live, nobody else can take the run.
    assert engine.claim("w2") is None
    # The first worker is gone. Its lease runs out and another worker takes over.
    clock.advance(seconds=engine.LEASE.total_seconds() + 1)
    drive("w2")
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "planning"
    assert (run["steps"][0]["status"], run["steps"][0]["attempts"]) == ("pending", 1)
    clock.advance(seconds=5)  # past the pause before a retry
    drive("w2")
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "completed"
    assert (run["steps"][0]["status"], run["steps"][0]["attempts"]) == ("succeeded", 2)
    failures = [
        data["payload"]
        for kind, _, data in events(client, researcher, org, run_id)
        if kind == "step.failed"
    ]
    assert [(f["reason"], f["retry"]) for f in failures] == [
        ("The worker stopped while this step was running.", True)
    ]


def test_a_worker_that_lost_its_run_cannot_record_a_result(stocked, clock):
    client, org, _, researcher, _ = stocked
    _, run_id = start(client, researcher, org)
    org_id, held_run, step_id = hold("slow")
    clock.advance(seconds=engine.LEASE.total_seconds() + 1)
    drive("fast")  # takes over and puts the step back
    clock.advance(seconds=5)
    _, _, again = hold("fast")
    assert again == step_id
    # The slow worker finally finishes. Its result is thrown away.
    assert engine._execute("slow", org_id, held_run, step_id, get_settings()) is False
    run = run_of(client, researcher, org, run_id)
    assert (run["steps"][0]["status"], run["steps"][0]["output"]) == ("running", None)
    assert engine._execute("fast", org_id, held_run, step_id, get_settings()) is True
    engine.release(held_run, "fast")
    drive("fast")
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "completed"
    completed = [k for k, _, _ in events(client, researcher, org, run_id) if k == "step.completed"]
    assert len(completed) == 5  # each step once, the plan included


def flaky(monkeypatch, kind, failures):
    """Makes a step raise the given failures, one a call, before it works again."""
    real = work.HANDLERS[kind]
    pending = list(failures)
    calls = []

    def run(ctx):
        calls.append(ctx.step.attempts)
        if pending:
            raise pending.pop(0)
        return real.run(ctx)

    monkeypatch.setitem(work.HANDLERS, kind, work.Handler(run, real.calls, real.fresh_for))
    return calls


def test_a_failure_that_may_pass_is_retried_with_a_growing_pause(stocked, clock, monkeypatch):
    client, org, _, researcher, _ = stocked
    calls = flaky(monkeypatch, "screen", [work.Retry("The catalog was busy.")] * 2)
    _, run_id = start(client, researcher, org)
    drive()
    run = run_of(client, researcher, org, run_id)
    assert (run["status"], kinds(run, "pending")) == ("running", ["screen"])
    clock.advance(seconds=1)
    drive()  # too soon: the first pause is two seconds and a little
    assert calls == [1]
    clock.advance(seconds=3)
    drive()
    assert calls == [1, 2]
    clock.advance(seconds=6)
    drive()
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "completed"
    assert calls == [1, 2, 3]
    assert run["steps"][1]["attempts"] == 3
    # Every try counts against the limit on steps.
    assert run["spent"]["steps"] == 7


def test_a_critical_step_that_keeps_failing_fails_the_run(stocked, clock, monkeypatch):
    client, org, _, researcher, _ = stocked
    flaky(monkeypatch, "screen", [work.Retry("The catalog was busy.")] * 10)
    _, run_id = start(client, researcher, org)
    for _ in range(engine.MAX_ATTEMPTS + 1):
        drive()
        clock.advance(seconds=120)
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "failed"
    assert run["status_reason"] == "Screen the catalog: The catalog was busy."
    assert (run["steps"][1]["status"], run["steps"][1]["attempts"]) == (
        "failed_final",
        engine.MAX_ATTEMPTS,
    )
    assert run["steps"][1]["error"] == "The catalog was busy."
    assert run["finished_at"]


def test_an_unexpected_error_fails_the_step_without_showing_its_details(stocked, monkeypatch):
    client, org, _, researcher, _ = stocked
    flaky(monkeypatch, "screen", [RuntimeError("password=hunter2 at 10.0.0.5")])
    _, run_id = start(client, researcher, org)
    drive()
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "failed"
    assert run["steps"][1]["error"] == "An unexpected error stopped this step."
    assert "hunter2" not in json.dumps(run)
    assert (
        "hunter2"
        not in client.get(f"{API}/runs/{run_id}/events", headers=researcher.headers(org)).text
    )


def test_a_source_that_asks_us_to_slow_down_makes_the_run_wait(stocked, clock, monkeypatch):
    client, org, _, researcher, _ = stocked
    calls = flaky(monkeypatch, "screen", [work.Wait("Too many requests to this source.", 60)])
    _, run_id = start(client, researcher, org)
    drive()
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "waiting_provider"
    assert run["status_reason"] == "Too many requests to this source."
    assert run["retry_at"] is not None
    # Waiting uses up neither an attempt nor a step of the limit.
    assert (run["steps"][1]["status"], run["steps"][1]["attempts"]) == ("pending", 0)
    assert run["spent"]["steps"] == 1
    clock.advance(seconds=30)
    drive()
    assert run_of(client, researcher, org, run_id)["status"] == "waiting_provider"
    clock.advance(seconds=31)
    drive()
    run = run_of(client, researcher, org, run_id)
    assert (run["status"], run["retry_at"]) == ("completed", None)
    assert calls == [1, 1]
    assert run["steps"][1]["attempts"] == 1


def test_a_failed_run_is_resumed_as_a_new_attempt(stocked, monkeypatch):
    client, org, _, researcher, _ = stocked
    flaky(monkeypatch, "screen", [work.Fail("The screen is broken.")])
    created, run_id = start(client, researcher, org)
    drive()
    assert run_of(client, researcher, org, run_id)["status"] == "failed"
    not_yet = client.post(f"{API}/runs/{run_id}/cancel", headers=researcher.headers(org))
    assert not_yet.status_code == 409

    resumed = client.post(f"{API}/runs/{run_id}/resume", headers=researcher.headers(org))
    assert resumed.status_code == 200, resumed.text
    fresh = resumed.json()
    assert fresh["id"] != run_id
    assert (fresh["attempt"], fresh["resumed_from"], fresh["status"]) == (2, run_id, "queued")
    old = run_of(client, researcher, org, run_id)
    assert (old["status"], old["latest"]) == ("failed", False)
    # Only the newest attempt can be resumed, and only one attempt runs at a time.
    stale = client.post(f"{API}/runs/{run_id}/resume", headers=researcher.headers(org))
    assert (stale.status_code, stale.json()["code"]) == (409, "not_latest")
    busy = client.post(f"{API}/runs/{fresh['id']}/resume", headers=researcher.headers(org))
    assert (busy.status_code, busy.json()["code"]) == (409, "not_resumable")
    drive()
    done = run_of(client, researcher, org, fresh["id"])
    assert done["status"] == "completed"
    listed = client.get(f"{API}/missions/{created['id']}", headers=researcher.headers(org)).json()
    assert [(r["attempt"], r["status"]) for r in listed["runs"]] == [
        (2, "completed"),
        (1, "failed"),
    ]


def test_a_run_stops_when_the_person_who_started_it_has_left(stocked):
    client, org, owner, researcher, _ = stocked
    _, run_id = start(client, researcher, org)
    removed = client.delete(f"{API}/members/{researcher.user_id()}", headers=owner.headers(org))
    assert removed.status_code == 204, removed.text
    drive()
    run = run_of(client, owner, org, run_id)
    assert run["status"] == "failed"
    assert "can no longer do research in this workspace" in run["status_reason"]


def test_the_planner_cannot_loop_without_adding_work(stocked, monkeypatch):
    client, org, _, researcher, _ = stocked
    same = director.Add(
        [director.StepSpec("plan", "plan", "Check what this workspace can research")]
    )
    monkeypatch.setattr(director, "next_action", lambda view: same)
    _, run_id = start(client, researcher, org)
    drive()
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "failed"
    assert run["status_reason"].startswith("The plan did not advance.")


# --- Amazon, through the workspace's own account (stand-in answers) ---------------------------

SEARCHING = {"keywords": ["garlic press"], "price_min": None, "price_max": None}


def searching(**changes):
    body = mission(depth="standard", constraints=SEARCHING | {"categories_include": []})
    body.update(changes)
    return body


def calls_logged(admin_engine):
    with admin_engine.connect() as conn:
        return conn.execute(text("select count(*) from provider_calls")).scalar_one()


def test_a_connected_account_finds_adds_and_reads_items_within_the_call_limit(
    team, amazon, admin_engine
):
    client, org, owner, researcher, _ = team
    connect(client, owner, org)
    found = client.post(
        f"{API}/missions/estimate", json=searching(), headers=researcher.headers(org)
    ).json()
    # An empty catalog is no obstacle when there are words to search for.
    assert found["blockers"] == []
    assert [stage["title"] for stage in found["stages"]] == [
        "Plan",
        "Discover",
        "Screen",
        "Refresh",
        "Score",
        "Challenge",
        "Check",
    ]
    assert found["provider_calls"]["high"] == 1 + 2 * 5 + 2 * 5

    _, run_id = start(client, researcher, org, searching())
    drive()
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "completed", run["status_reason"]
    assert kinds(run) == [
        "plan",
        "amazon_search",
        "amazon_item",
        "amazon_item",
        "screen",
        "analyse",
        "challenge",
        "wrap_up",
    ]
    assert [s["stage"] for s in run["steps"]][1:4] == ["discover"] * 3
    assert run["steps"][1]["output"]["data"]["new_asins"] == ["B0AAAAAAA1", "B0AAAAAAA9"]
    assert run["result"]["counts"] == {
        "screened": 2,
        "candidates": 2,
        "added": 2,
        "read": 2,
        "recall_searches": 0,
        "interest_lookups": 0,
    }
    assert [c["asin"] for c in run["result"]["candidates"]] == ["B0AAAAAAA1", "B0AAAAAAA9"]
    assert run["result"]["candidates"][0]["price"] == "16.99"
    # Every real request is counted once: sign-in, one search, two calls for each item.
    assert len(amazon.seen) == 6
    assert run["spent"]["provider_calls"] == 6
    assert calls_logged(admin_engine) == 6
    products = client.get(f"{API}/products", headers=researcher.headers(org)).json()
    assert products["total"] == 2


def test_an_item_amazon_does_not_have_leaves_a_gap_not_a_failed_run(team, amazon, admin_engine):
    client, org, owner, researcher, _ = team
    connect(client, owner, org)
    amazon.refuse = {"/catalog/2022-04-01/items/B0AAAAAAA9": 404}
    _, run_id = start(client, researcher, org, searching())
    drive()
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "completed_partial"
    failed = next(step for step in run["steps"] if step["status"] == "failed_final")
    assert (failed["kind"], failed["critical"]) == ("amazon_item", False)
    assert run["result"]["failures"] == [f"Add B0AAAAAAA9 from Amazon: {failed['error']}"]
    assert [c["asin"] for c in run["result"]["candidates"]] == ["B0AAAAAAA1"]
    # The item that failed was not left half-added to the catalog.
    assert client.get(f"{API}/products", headers=researcher.headers(org)).json()["total"] == 1
    spent, asked = run["spent"]["provider_calls"], len(amazon.seen)
    assert spent == asked == calls_logged(admin_engine) == 5

    # Trying the step again starts a new attempt that keeps what succeeded and is still
    # fresh: only the missing item is asked for.
    amazon.refuse = {}
    busy = client.post(
        f"{API}/steps/{run['steps'][0]['id']}/retry", headers=researcher.headers(org)
    )
    assert (busy.status_code, busy.json()["code"]) == (409, "step_not_failed")
    retried = client.post(f"{API}/steps/{failed['id']}/retry", headers=researcher.headers(org))
    assert retried.status_code == 200, retried.text
    fresh = retried.json()
    assert (fresh["attempt"], fresh["resumed_from"]) == (2, run_id)
    drive()
    done = run_of(client, researcher, org, fresh["id"])
    assert done["status"] == "completed"
    reused = [(s["kind"], s["reused"]) for s in done["steps"]]
    assert reused == [
        ("plan", False),
        ("amazon_search", True),
        ("amazon_item", True),
        ("amazon_item", False),
        ("screen", False),
        ("analyse", False),
        ("challenge", False),
        ("wrap_up", False),
    ]
    assert len(amazon.seen) == asked + 2
    assert done["spent"]["provider_calls"] == 2
    assert done["result"]["counts"]["candidates"] == 2


def test_the_plan_stays_inside_the_limit_on_calls(team, amazon):
    client, org, owner, researcher, _ = team
    connect(client, owner, org)
    _, run_id = start(client, researcher, org, searching(limits={"provider_calls": 3}))
    drive()
    run = run_of(client, researcher, org, run_id)
    # One search (with the sign-in, two calls) leaves room for no item: none is planned,
    # and the run completes without pausing or overspending.
    assert run["status"] == "completed"
    assert kinds(run) == ["plan", "amazon_search", "screen", "analyse", "challenge", "wrap_up"]
    assert run["spent"]["provider_calls"] == 2
    assert run["result"]["summary"] == "No product in your catalog fits these constraints."


def test_amazon_refusing_the_account_ends_the_search_but_not_the_run(stocked, amazon):
    client, org, owner, researcher, _ = stocked
    connect(client, owner, org)
    amazon.sign_in_status = 401
    _, run_id = start(
        client,
        researcher,
        org,
        mission(depth="standard", constraints={"keywords": ["garlic press"]}),
    )
    drive()
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "completed_partial"
    search = next(step for step in run["steps"] if step["kind"] == "amazon_search")
    assert search["status"] == "failed_final"
    assert "secret internal detail" not in json.dumps(run)
    assert run["result"]["counts"]["candidates"] == 3


# --- the database ----------------------------------------------------------------------------


def test_one_workspace_never_sees_or_steers_anothers_run(stocked, register):
    client, org, _, researcher, _ = stocked
    created, run_id = start(client, researcher, org)
    mallory = register("mallory@example.com")
    other = mallory.create_org("Other")
    as_mallory = mallory.headers(other)
    for method, path in (
        ("GET", f"/missions/{created['id']}"),
        ("DELETE", f"/missions/{created['id']}"),
        ("GET", f"/runs/{run_id}"),
        ("GET", f"/runs/{run_id}/events"),
        ("POST", f"/runs/{run_id}/cancel"),
        ("POST", f"/runs/{run_id}/resume"),
    ):
        assert client.request(method, API + path, headers=as_mallory).status_code == 404, path
    assert client.get(f"{API}/missions", headers=as_mallory).json() == []
    assert run_of(client, researcher, org, run_id)["status"] == "queued"


def test_events_cannot_be_rewritten_by_the_application(stocked):
    client, org, _, researcher, _ = stocked
    start(client, researcher, org)
    app = create_engine(APP_URL)
    with app.connect() as conn:
        conn.execute(text("select set_config('app.org_id', :v, true)"), {"v": org})
        assert conn.execute(text("select count(*) from run_events")).scalar_one() == 1
        with pytest.raises(DBAPIError, match="permission denied"):
            conn.execute(text("update run_events set type = 'x'"))
    app.dispose()


def test_the_queue_holds_identifiers_and_nothing_else(admin_engine):
    with admin_engine.connect() as conn:
        columns = conn.execute(
            text(
                "select column_name from information_schema.columns "
                "where table_schema = 'public' and table_name = 'run_queue'"
            )
        ).scalars()
        assert set(columns) == {"run_id", "org_id", "available_at", "lease_owner", "lease_until"}


def test_a_mission_has_one_unfinished_run_at_most(stocked, admin_engine):
    client, org, _, researcher, _ = stocked
    created, _ = start(client, researcher, org)
    with (
        admin_engine.connect() as conn,
        pytest.raises(DBAPIError, match="research_runs_one_active"),
    ):
        conn.execute(
            text(
                "insert into research_runs (id, org_id, mission_id, attempt, status, constraints,"
                " budget, spent, started_by) select gen_random_uuid(), org_id, mission_id, 2,"
                " 'queued', constraints, budget, spent, started_by from research_runs"
                " where mission_id = :m"
            ),
            {"m": created["id"]},
        )
