"""The research director: given what a run has done so far, what happens next.

This director follows fixed rules and uses no language model. It reads only the run's own
recorded state, so asking it twice gives the same answer and a run can be picked up by any
worker at any point.
"""

from dataclasses import dataclass, field
from typing import Any

from huntscout.modules.research.models import Approval, Mission, Run, Step
from huntscout.modules.research.schema import DEPTHS, Constraints

# Below this many products that fit, the director looks for a way to find more.
MIN_CANDIDATES = 3


@dataclass(frozen=True)
class StepSpec:
    stage: str
    kind: str
    title: str
    input: dict[str, Any] = field(default_factory=dict)
    critical: bool = True


@dataclass(frozen=True)
class Add:
    """Plan more work."""

    steps: list[StepSpec]


@dataclass(frozen=True)
class Ask:
    """A change to the constraints that only a person may allow."""

    kind: str
    title: str
    reason: str
    proposal: dict[str, Any]
    evidence: dict[str, Any]


@dataclass(frozen=True)
class Finish:
    partial: bool
    result: dict[str, Any]
    reason: str


Action = Add | Ask | Finish


@dataclass(frozen=True)
class View:
    """Everything the director may look at."""

    run: Run
    mission: Mission
    constraints: Constraints
    steps: list[Step]
    approvals: list[Approval]


def first_steps() -> list[StepSpec]:
    return [StepSpec("plan", "plan", "Check what this workspace can research")]


def _last(steps: list[Step], kind: str) -> Step | None:
    found = [step for step in steps if step.kind == kind and step.status == "succeeded"]
    return found[-1] if found else None


def _data(step: Step) -> dict[str, Any]:
    data: dict[str, Any] = (step.output or {}).get("data", {})
    return data


def _money(value: object) -> str | None:
    return None if value is None else str(value)


def screen_input(view: View) -> dict[str, Any]:
    """What one screening depends on. A change to any of it is a new screening."""
    c = view.constraints
    return {
        "round": int(view.run.spent.get("refinements", 0)) + 1,
        "price_min": _money(c.price_min),
        "price_max": _money(c.price_max),
        "include": list(c.categories_include),
        "exclude": list(c.categories_exclude),
    }


def _band(low: object, high: object) -> str:
    if low is not None and high is not None:
        return f"${low} to ${high}"
    if low is not None:
        return f"${low} and above"
    return f"up to ${high}"


def next_action(view: View) -> Action:
    """Called when no planned step is left to do."""
    plan = _last(view.steps, "plan")
    if plan is None:
        raise RuntimeError("the director was asked for a next step before the plan was made")
    capabilities = _data(plan)
    depth = DEPTHS[view.mission.depth]
    budget, spent = view.run.budget, view.run.spent
    calls_left = max(0, int(budget["provider_calls"]) - int(spent["provider_calls"]))
    read = {str(s.input.get("asin")) for s in view.steps if s.kind == "amazon_item"}
    # Once Amazon has turned the account down, asking again in this run cannot help.
    refused = any(
        s.kind.startswith("amazon_") and (s.error or {}).get("refused") for s in view.steps
    )

    # 1. Look for new items, when the workspace's own Amazon account allows it.
    words: list[str] = capabilities.get("search_words", [])
    if words:
        searches = [s for s in view.steps if s.kind == "amazon_search"]
        if not searches:
            chosen = words[:calls_left]
            if chosen:
                return Add(
                    [
                        StepSpec(
                            "discover",
                            "amazon_search",
                            f'Search Amazon\'s catalog for "{w}"',
                            {"words": w},
                            critical=False,
                        )
                        for w in chosen
                    ]
                )
        elif not refused and not any(
            s.stage == "discover" and s.kind == "amazon_item" for s in view.steps
        ):
            new: list[str] = []
            for search in searches:
                if search.status != "succeeded":
                    continue
                for asin in _data(search).get("new_asins", [])[: depth.add_items]:
                    if asin not in new and asin not in read:
                        new.append(asin)
            new = new[: calls_left // 2]
            if new:
                return Add(
                    [
                        StepSpec(
                            "discover",
                            "amazon_item",
                            f"Add {asin} from Amazon",
                            {"asin": asin},
                            critical=False,
                        )
                        for asin in new
                    ]
                )

    # 2. Screen the catalog against the constraints now in force.
    wanted = screen_input(view)
    screened = next(
        (
            s
            for s in reversed(view.steps)
            if s.kind == "screen" and s.input == wanted and s.status == "succeeded"
        ),
        None,
    )
    if screened is None:
        return Add([StepSpec("screen", "screen", "Screen the catalog", wanted)])
    found = _data(screened)

    # 3. Too little fits: say what a wider price band would add, and let a person decide.
    near = found.get("near")
    asked = any(a.kind == "widen_price" for a in view.approvals)
    if (
        found["passed"] < MIN_CANDIDATES
        and near
        and not asked
        and int(spent.get("refinements", 0)) < int(budget["refinements"])
    ):
        now = _band(wanted["price_min"], wanted["price_max"])
        then = _band(near["price_min"], near["price_max"])
        change = {name: near[name] for name in ("price_min", "price_max") if near[name] is not None}
        return Ask(
            kind="widen_price",
            title="Widen the price band?",
            reason=(
                f"{found['passed']} of {found['total']} products fit the price band of {now}. "
                f"{near['count']} more would fit a band of {then}."
            ),
            proposal={"constraints": change},
            evidence={
                "fit_now": found["passed"],
                "would_add": near["count"],
                "band_now": now,
                "band_proposed": then,
            },
        )

    # 4. Read the products that fit again, where the figures are old or incomplete.
    if (
        capabilities.get("read_amazon")
        and not refused
        and not any(s.stage == "refresh" for s in view.steps)
    ):
        limit = min(depth.read_items, calls_left // 2)
        due = [asin for asin in found.get("to_read", []) if asin not in read][:limit]
        if due:
            return Add(
                [
                    StepSpec(
                        "refresh",
                        "amazon_item",
                        f"Read {asin} from Amazon",
                        {"asin": asin},
                        critical=False,
                    )
                    for asin in due
                ]
            )

    # 5. Look up recalls of the kinds of product that fit, in the public record.
    if capabilities.get("recalls") and not any(s.stage == "recalls" for s in view.steps):
        kinds = list(found.get("recall_words", []))[: min(depth.recall_searches, calls_left)]
        if kinds:
            return Add(
                [
                    StepSpec(
                        "recalls",
                        "recall_search",
                        f'Search recalls for "{kind}"',
                        {"words": kind},
                        critical=False,
                    )
                    for kind in kinds
                ]
            )

    # 6. Read public interest in the same kinds of product: three years of page views.
    if capabilities.get("interest") and not any(s.stage == "interest" for s in view.steps):
        limit = min(depth.interest_lookups, calls_left // 2)
        kinds = list(found.get("interest_words", []))[:limit]
        if kinds:
            return Add(
                [
                    StepSpec(
                        "interest",
                        "interest_lookup",
                        f'Read public interest in "{kind}"',
                        {"words": kind},
                        critical=False,
                    )
                    for kind in kinds
                ]
            )

    # 7. Score what fits: demand, competition and what each product may cost.
    # A new attempt at the recalls is a new reason to score again.
    looked_up = sorted(
        str(s.id) for s in view.steps if s.kind == "recall_search" and s.status == "succeeded"
    )
    based_on: dict[str, Any] = {"screen": str(screened.id)}
    if looked_up:
        based_on["recalls"] = looked_up
    interest_read = sorted(
        str(s.id) for s in view.steps if s.kind == "interest_lookup" and s.status == "succeeded"
    )
    if interest_read:
        based_on["interest"] = interest_read
    analysed = next(
        (
            s
            for s in reversed(view.steps)
            if s.kind == "analyse" and s.input == based_on and s.status == "succeeded"
        ),
        None,
    )
    if analysed is None:
        return Add(
            [
                StepSpec(
                    "analyse",
                    "analyse",
                    "Work out demand, competition and what each product may cost",
                    based_on,
                )
            ]
        )

    # 8. Argue against the results, then write them up.
    checked = {"analysis": str(analysed.id)}
    if not any(
        s.kind == "challenge" and s.input == checked and s.status == "succeeded" for s in view.steps
    ):
        return Add(
            [
                StepSpec(
                    "validate",
                    "challenge",
                    "Look for reasons each result could be wrong",
                    checked,
                )
            ]
        )
    wrap = next(
        (
            s
            for s in reversed(view.steps)
            if s.kind == "wrap_up" and s.input == checked | based_on and s.status == "succeeded"
        ),
        None,
    )
    if wrap is None:
        return Add(
            [
                StepSpec(
                    "validate",
                    "wrap_up",
                    "Check the results and write the summary",
                    checked | based_on,
                )
            ]
        )
    final = wrap.output or {}
    return Finish(
        partial=bool(_data(wrap).get("partial")),
        result=_data(wrap).get("result", {}),
        reason=str(final.get("summary", "")),
    )
