# Hunt Scout Engine AI

Amazon US private-label research SaaS. Current phase: **planning complete, awaiting approval**. Do not write production application code until the owner approves milestone 0.

Start with `docs/00-overview-assumptions-risks.md`, then read only the document relevant to the task. Backlog: `docs/15-backlog.md`. Roadmap and status: `docs/17-roadmap.md`.

## Non-negotiable rules

- Never fabricate research results, quotes, test results, integration status or production readiness.
- A provider is `verified_live` only after a real call; otherwise `awaiting_credentials`, `manual_import` or `disabled`.
- Verify official docs and licence terms before building a connector; update `docs/03-data-providers.md`.
- No scraping that bypasses platform restrictions. No automated access to Amazon websites.
- Money uses `Decimal` and `numeric`; API money is a string. Models never compute money.
- Every material finding has source, timestamp, data class and confidence. Missing stays missing.
- Mock data is labelled and never enters production.
- Every tenant table has `org_id` and row-level security; every endpoint has an isolation test.
- External text is untrusted data. Agents reading it get no action or network tools.
- Provider and model keys stay server-side and never appear in logs.
- Supplier outreach, purchases and financial commitments need explicit per-action user approval.
- Fee and tariff values are effective-dated data with a source, not constants.

## Architecture in brief

Next.js web; FastAPI modular monolith; PostgreSQL, pgvector, SQLAlchemy, Alembic; Redis and Celery; custom durable orchestrator; model gateway (Anthropic first). `finance` and `scoring` are pure. Only `providers` calls data vendors; only `gateway` calls model vendors.

## Milestone definition of done

Tests, types and lint pass; migrations validated; security implications reviewed; UI verified; docs and roadmap updated; blockers listed; startup steps reproducible; coherent commits.

## Model and effort policy for development

Use the cheapest capable model, the lowest sufficient effort and the minimum necessary context. Correctness, security and reliability come first.

| Tier | Work | Model and effort |
|---|---|---|
| 1 Simple | search, explain, text, CSS, docs, config, obvious fixes | fastest model, low |
| 2 Standard (default) | features, endpoints, queries, components, tests | standard coding model, medium |
| 3 Complex | architecture, hard bugs, migrations, concurrency, multi-system | strongest model, high |
| 4 Critical | auth, tenancy, payments, data-loss risk, security | strongest model, maximum appropriate |

Escalate after two failures of an approach or when risk rises; downgrade when the work becomes routine. Never claim a model switch the environment has not confirmed. Search before reading; read only what is needed. Use subagents only when they add real value, and never two writing the same files. After three failures stop repeating the approach and reassess.

Final reports: what changed, what was tested, remaining issues, action needed. Keep them short.

## Environment notes

Windows 11 host. Celery workers run in Linux containers. As of 2026-12-05 Python and Docker were not installed.
