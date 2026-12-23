# Technical Architecture

## Shape

A modular monolith (one Python codebase, one web app) with research workers that scale separately. See [ADR-001](18-adrs.md).

**As built (milestone 3):** there is no Redis and no Celery. The queue is a table in PostgreSQL, and the research worker runs as a thread inside the API by default or as its own process ([ADR-012](18-adrs.md), [08](08-workflow-state-machine.md)). There is no model gateway yet: a mission completes without a model. The diagram below is the first plan and is kept for the parts not built yet.

```mermaid
flowchart LR
  B[Browser] --> W[Next.js web]
  W -->|REST + SSE| A[FastAPI API]
  A --> P[(PostgreSQL + pgvector)]
  A --> R[(Redis)]
  A -->|enqueue| R
  R --> K[Celery research workers]
  K --> P
  K --> G[Model gateway]
  K --> D[Provider adapters]
  A --> D
  G --> M[Anthropic API]
  D --> X[Keepa and other sources]
  K --> S[(S3-compatible storage)]
  A --> I[Managed auth]
  A --> BL[Billing provider]
```

## Stack

| Layer | Choice | Note |
|---|---|---|
| Web | Next.js, TypeScript, Tailwind, shadcn/ui, TanStack Table and Query, ECharts | API types generated from OpenAPI |
| API | Python 3.13+, FastAPI, Pydantic v2 | |
| Data | PostgreSQL 17+, pgvector, SQLAlchemy 2, Alembic | |
| Queue | Built: table `run_queue` in PostgreSQL, claimed with `for update skip locked` | Planned first as Celery with Redis; changed under the free-resources decision. `HS_WORKER=inline` (default) runs the worker in the API; `HS_WORKER=off` plus `python -m huntscout.modules.research.worker` runs it apart |
| Orchestration | Custom Postgres-backed state machine | [ADR-002](18-adrs.md) |
| Models | Internal gateway, Anthropic first | [ADR-003](18-adrs.md) |
| Embeddings | Separate adapter (Anthropic has no embeddings endpoint); local model or hosted provider | Decide at keyword milestone |
| Auth | Managed OIDC provider with organisations | [ADR-005](18-adrs.md) |
| Realtime | Built: Server-Sent Events backed by an event table | Replayable with `Last-Event-ID`; the web proxy passes the stream through unbuffered |
| Observability | OpenTelemetry, Sentry, structured JSON logs | |

## Repository layout

```
apps/web/                 Next.js
apps/api/src/huntscout/
  core/                   config, db, auth context, errors, money
  modules/
    identity/ billing/ providers/ catalog/ research/
    agents/ scoring/ finance/ sourcing/ compliance/ reports/ usage/
  gateway/                model gateway
  modules/research/worker.py   the queue worker (no separate workers/ package was needed)
apps/api/tests/
packages/api-client/      generated TypeScript types
infra/                    docker compose, Dockerfiles, deploy config
docs/
```

## Module rules

- A module exposes a service interface; other modules do not query its tables directly.
- `finance` and `scoring` are pure: no network, no database, no clock. Inputs in, results out. This makes them reproducible and easy to test.
- Only `providers` talks to data vendors. Only `gateway` talks to model vendors.
- Every request and task runs inside a tenant context that sets the database row-level security variable.

## Model gateway

One interface: `complete(task_class, system, input, output_schema, budget_ref)`.

- Routes by task class from configuration ([07](07-agents.md)).
- Uses structured outputs and validates with Pydantic; one repair retry, then fail the step.
- Does not rely on forced tool choice or sampling parameters (not accepted by current Claude models).
- Handles `refusal` and `max_tokens` stop reasons explicitly.
- Reserves budget before the call and settles from reported usage after.
- Records model ID, prompt version, token usage, cache usage, latency and cost.
- Keeps stable prefixes first to benefit from prompt caching; uses the batch API for non-interactive bulk extraction.

## Data flow for a finding

provider call → raw payload stored (if licence allows) → normalised record with provenance → `evidence` rows → deterministic metrics → agent interpretation citing evidence IDs → validation → `finding` → score → report.

## Scaling path

Web and API scale horizontally. Workers split into queues (`interactive`, `research`, `bulk`) and scale independently. Provider token buckets are global in Redis so adding workers never exceeds quotas. Extract a service only when a module needs a different runtime or scaling profile.
