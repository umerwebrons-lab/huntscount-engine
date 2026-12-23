"""The run state machine and its limits. Pure: no database, no network, no clock."""

from enum import StrEnum
from typing import Any


class Status(StrEnum):
    queued = "queued"
    planning = "planning"
    running = "running"
    waiting_approval = "waiting_approval"
    waiting_provider = "waiting_provider"
    paused = "paused"
    validating = "validating"
    completed = "completed"
    completed_partial = "completed_partial"
    failed = "failed"
    cancelling = "cancelling"
    cancelled = "cancelled"


S = Status

TERMINAL = frozenset({S.completed, S.completed_partial, S.failed, S.cancelled})
# A worker may pick the run up straight away.
WORKING = frozenset({S.queued, S.planning, S.running, S.validating, S.cancelling})
# The three states in which steps are executed.
ACTIVE = frozenset({S.planning, S.running, S.validating})

_MOVES: dict[Status, frozenset[Status]] = {
    S.queued: frozenset({S.planning, S.cancelled}),
    S.planning: frozenset({S.running, S.failed, S.cancelling}),
    S.running: frozenset(
        {
            S.waiting_approval,
            S.waiting_provider,
            S.paused,
            S.validating,
            S.failed,
            S.cancelling,
        }
    ),
    S.waiting_approval: frozenset({S.running, S.cancelling}),
    S.waiting_provider: frozenset({S.running, S.cancelling}),
    S.paused: frozenset({S.running, S.cancelling}),
    S.validating: frozenset({S.running, S.completed, S.completed_partial, S.failed, S.cancelling}),
    S.cancelling: frozenset({S.cancelled}),
    S.completed: frozenset(),
    S.completed_partial: frozenset(),
    S.failed: frozenset(),
    S.cancelled: frozenset(),
}


def can(current: Status, to: Status) -> bool:
    return to in _MOVES[current]


def path(current: Status, to: Status) -> list[Status]:
    """The moves that take a run from one state to another, through `running` if needed.

    Planning and validating can only pause, wait or go back by way of `running`.
    """
    if can(current, to):
        return [to]
    if current in ACTIVE and can(current, S.running) and can(S.running, to):
        return [S.running, to]
    raise ValueError(f"a run cannot go from {current} to {to}")


# Stage of the plan -> the state the run shows while that stage is worked on.
def working_status(stage: str) -> Status:
    if stage == "plan":
        return S.planning
    if stage == "validate":
        return S.validating
    return S.running


# What a run may use. Each is a ceiling; `spent` counts the same names.
LIMITS = ("steps", "provider_calls", "refinements", "seconds")
LIMIT_NAMES = {
    "steps": "steps",
    "provider_calls": "calls to data sources",
    "refinements": "rounds of refinement",
    "seconds": "working time",
}


def blank_spent() -> dict[str, Any]:
    return dict.fromkeys(LIMITS, 0) | {"usd": "0.00", "model_tokens": 0}


def exceeded(budget: dict[str, Any], spent: dict[str, Any], extra: dict[str, int]) -> str | None:
    """The first limit that `extra` would pass, or None when everything fits."""
    for name in LIMITS:
        if int(spent.get(name, 0)) + int(extra.get(name, 0)) > int(budget.get(name, 0)):
            return name
    return None


def add(spent: dict[str, Any], extra: dict[str, int]) -> dict[str, Any]:
    """A new `spent` with `extra` added. Never negative."""
    out = dict(spent)
    for name, amount in extra.items():
        out[name] = max(0, int(out.get(name, 0)) + int(amount))
    return out
