# Research Workflow State Machine

## Run states

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> planning
  planning --> running
  running --> waiting_approval
  waiting_approval --> running: approved or rejected
  running --> waiting_provider: quota or outage
  waiting_provider --> running: tokens refilled or recovered
  running --> paused: budget cap
  paused --> running: user raises cap and resumes
  running --> validating
  validating --> running: gaps found and budget remains
  validating --> completed
  validating --> completed_partial
  running --> failed
  queued --> cancelled
  planning --> cancelling
  running --> cancelling
  waiting_approval --> cancelling
  waiting_provider --> cancelling
  paused --> cancelling
  validating --> cancelling
  cancelling --> cancelled
  failed --> queued: resume as new attempt
  cancelled --> queued: resume as new attempt
  completed --> [*]
  completed_partial --> [*]
```

## Step states

`pending → leased → running → succeeded | failed_retryable → pending | failed_final | skipped | cancelled`

## Guarantees

| Concern | Mechanism |
|---|---|
| Durability | State lives in PostgreSQL; the queue only carries step IDs |
| At-least-once delivery | Unique `idempotency_key = hash(run, step kind, input)`; completed steps are not re-executed |
| Crashed worker | Lease with heartbeat; a reaper returns expired leases to `pending` |
| Concurrency | Optimistic `version` on the run; the transition function is the only writer of status |
| Ordering | Step dependencies form a DAG extended only by the Director's validated plans |
| Events | Written in the same transaction as the state change; SSE reads the table |
| Queue loss | A sweeper re-enqueues `pending` steps that have no message |

## Budgets

Per run: spend (USD), model tokens, provider tokens, steps, refinement rounds, wall-clock. Before a call, reserve the estimated cost atomically; if the reservation fails, move to `paused`. Afterwards settle with actual usage. Organisation monthly entitlements are checked the same way. An external call whose outcome is unknown is recorded as spent.

## Retries

| Error | Action |
|---|---|
| Network, 5xx | Backoff with jitter, max 4 |
| Rate or token limit | Move to `waiting_provider` with `retry_at`; does not consume an attempt |
| Auth failure | Fail; ask user to fix the credential |
| Schema validation | One repair call, then fail the step |
| Model refusal | No automatic rewording; mark step failed with reason |
| Non-critical step fails finally | Continue; run ends `completed_partial` with the gap listed |

## Cancel, retry, resume

- **Cancel:** sets `cancelling`; workers check between calls; unfinished steps become `cancelled`; evidence and spend are kept.
- **Retry step:** allowed for `failed_final`; downstream steps that depended on it are invalidated.
- **Resume:** new attempt that reuses succeeded steps whose input hash is unchanged and whose evidence is within freshness limits; stale ones re-run. Changing constraints starts a new run.

## Approvals

An approval request stores the proposed change, reason, evidence and cost impact. It expires after 7 days, after which the Director finishes within the original constraints. Approvals are audit-logged.
