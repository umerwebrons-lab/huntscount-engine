# Research Workflow State Machine

Built in milestone 3 ([notes](milestones/m3.md)). This document describes the engine as it is; where it differs from the first plan, the last section says how and why.

## Run states

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> planning
  planning --> running
  planning --> failed
  running --> waiting_approval
  waiting_approval --> running: approved, rejected or expired
  running --> waiting_provider: source busy
  waiting_provider --> running: retry time reached
  running --> paused: a limit is reached
  paused --> running: user raises the limit and resumes
  running --> validating
  validating --> running: more work planned
  validating --> completed
  validating --> completed_partial
  validating --> failed
  running --> failed
  queued --> cancelled
  planning --> cancelling
  running --> cancelling
  waiting_approval --> cancelling
  waiting_provider --> cancelling
  paused --> cancelling
  validating --> cancelling
  cancelling --> cancelled
  failed --> [*]: a new attempt may follow
  cancelled --> [*]: a new attempt may follow
  completed --> [*]
  completed_partial --> [*]: a new attempt may follow
```

Planning and validating can also pause, wait for a source or wait for an answer; they do so by way of `running`, so the diagram's moves stay the only ones. One function (`engine.move`) is the only writer of a run's status and refuses a move that is not in the table (`machine.py`).

A new attempt is a new run row for the same mission (`attempt + 1`, `resumed_from`), not a move of the old one. The database allows one unfinished run per mission.

## Step states

`pending → running → succeeded | failed_final | skipped | cancelled`

A step that will be tried again goes back to `pending` with the time before which it is not tried. A step copied from an earlier attempt is `succeeded` with `reused_from` set.

## Guarantees

| Concern | Mechanism |
|---|---|
| Durability | Runs, steps, events and the queue are rows in PostgreSQL. There is no other store |
| Queue | Table `run_queue`: one row per unfinished run with the time it is due. A worker claims the next due row with `for update skip locked` |
| Crashed worker | The claim is a lease of 120 seconds on the run, renewed at every step. An expired lease is claimable again; the abandoned step is retried |
| Stale worker | Before recording a result the worker locks the run and checks that it still holds the lease. If not, the result is discarded |
| At-least-once work | Unique `idempotency_key = hash(run, step kind, input)`; a finished step is not executed again |
| Concurrency | Every writer locks the run row first, then the queue row. `version` counts changes for clients |
| Ordering | One step at a time per run, in the order the director added them |
| Events | Written in the same transaction as the state change, numbered by a counter on the run. The stream reads the table. The application role can only add and read them |

## How a step runs

1. **Prepare** (one transaction): expire an old question, finish a cancel, pick the next step or ask the director for more, reserve the step's share of the limits, mark it running.
2. **Execute** (one transaction): do the work, then lock the run, confirm the lease, record the output, settle the limits, emit the events.
3. **On failure** (one transaction): classify it and retry, wait, fail the step, or fail the run.

## Limits

Per run: steps, calls to data sources, rounds of refinement, working time. Spend (USD) and model tokens are recorded and are always zero, because nothing a mission does is charged for and no model is used. Before a step its share is reserved; if that would pass a limit, the run moves to `paused` and says which limit. Afterwards the reservation is settled with what really happened: calls are counted from the requests that went out, including one whose answer never arrived.

Defaults by depth: quick 20 steps, 0 calls, 0 rounds, 5 minutes; standard 60, 40, 1, 15 minutes; deep 150, 120, 2, 30 minutes.

## Retries

| Error | Action |
|---|---|
| Source unavailable (network, 5xx), database unreachable | Back to `pending`; pause of `min(60, 2^attempts)` seconds plus jitter; at most 4 attempts |
| Source busy (rate limit) | Run moves to `waiting_provider` with `retry_at`; no attempt and no step is used up |
| Source refuses (bad request, sign-in or permission) | Step fails at once; the run plans no more work for that source |
| Unexpected error | Step fails with a fixed sentence; the details go to the server log only |
| Step fails finally, run can do without it | Continue; the run ends `completed_partial` with the gap listed |
| Step fails finally, run cannot do without it | Run moves to `failed` |

## Cancel, retry, resume

- **Cancel:** a queued run is cancelled at once. Otherwise the run moves to `cancelling`; if no step is running it is finished on the spot, else the worker finishes it after its step. Unfinished steps become `cancelled`; finished work, events and the count of what was used are kept.
- **Resume a paused run:** raise one or more limits (never lower them) and the same run continues.
- **New attempt:** for a failed, cancelled or partly completed run, and only for the mission's newest. It reuses succeeded steps with the same kind and input that are recent enough (a search 1 hour, an item 24 hours). Steps that only read the workspace are done again.
- **Retry step:** allowed for a `failed_final` step of a failed or partly completed run. It starts a new attempt as above.
- Changing constraints by hand means starting a new mission.

## Approvals

A question stores the proposed change, the reason and the counts behind it. While it is open the run is `waiting_approval` and holds no worker. Approve: the change is applied to the run's constraints, recorded in `strategy_revisions` with who approved it, and one round of refinement is used. Reject, or no answer in 7 days: the run goes on with the constraints as they were. Each kind of question is asked once per run. Every decision is in the audit log.

## Director

Fixed rules, no model (`director.py`): plan → discover → screen → ask if too few fit → read again → check → finish. It cannot widen a constraint without an approved question, and the step limit ends any run it fails to finish. Stages and their thresholds are in the [milestone notes](milestones/m3.md).

## Differences from the first plan

| Planned | Built | Why |
|---|---|---|
| Celery and Redis carry step IDs | A queue table in PostgreSQL; the worker runs inside the API by default (`HS_WORKER=inline`) or as its own process | Free resources only; runs on Windows; one store cannot disagree with itself |
| Lease per step; states `leased`, `failed_retryable` | Lease per run; a retried step returns to `pending` | One step at a time per run |
| A reaper and a sweeper | Not needed | An expired lease is claimable as it is; a queue in the same database cannot lose a message |
| Optimistic `version` as the concurrency control | Row locks; `version` kept for clients | Writers are few and short; a lock is simpler to prove right |
| `failed → queued`, `cancelled → queued` | A new run row per attempt | The old attempt stays readable |
| Retry step invalidates dependants | Retry step starts a new attempt | One rule for doing work again |
| Budgets in USD and tokens; organisation monthly entitlements | Steps, calls, rounds and time; no entitlements | Nothing is charged for; a single owner |
| Schema repair and model refusal rules | Not built | No model |
