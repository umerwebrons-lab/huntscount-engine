# Architecture Decision Records

All **Proposed** until the owner approves.

## ADR-001 Modular monolith with separate workers
**Context:** small team, many modules, long-running research. **Decision:** one API codebase with enforced module boundaries; Celery workers scale separately. **Consequences:** simple deploys and transactions; boundaries need discipline and import checks. **Rejected:** microservices (operational cost without a scaling need).

## ADR-002 Custom durable orchestrator instead of LangGraph
**Context:** runs need budgets, approvals, idempotency, tenant isolation, audit and resume, all of which are domain data we must store anyway. The flow is a staged DAG chosen by one director. **Decision:** a small state machine on PostgreSQL with Celery. **Consequences:** we own recovery logic and must test it hard; no second source of truth. **Revisit if:** graphs become deeply dynamic or we need features we are re-implementing.

**Update 2026-12-23:** built in milestone 3 without Celery; see ADR-012.

## ADR-003 Provider-independent model gateway, Anthropic first
**Decision:** all model calls go through one interface with task-class routing, schema validation, budgets and usage records. **Consequences:** we call the Messages API and host our own loop, which gives control over tools and budgets; provider-specific features stay inside the adapter. Anthropic's hosted Managed Agents is not used because run state, budgets and tenancy live in our database.

## ADR-004 Keepa as the primary product data provider
**Context:** its API terms permit storage, display to customers and derived results. **Decision:** build discovery and history on Keepa; support a platform key and customer keys. **Consequences:** single-vendor dependency, mitigated by the adapter; no raw-data export or public data API; deletion within 60 days if the contract ends; token throughput bounds speed.

## ADR-005 Managed authentication with application-owned authorization
**Decision:** a managed OIDC provider (Clerk proposed; Supabase Auth or Neon Auth acceptable) for identity; memberships, roles and entitlements in our database. **Consequences:** switching providers is contained. Verify pricing and organisation features before M0.

## ADR-006 PostgreSQL row-level security for tenant isolation
**Decision:** shared schema, `org_id`, RLS, non-bypass application role. **Consequences:** defence in depth; every task must set tenant context; tests enforce it.

## ADR-007 Deterministic finance and scoring
**Decision:** pure Decimal engines; models only explain results. **Consequences:** reproducible and testable; new fee types require code or table changes.

## ADR-008 Fees and tariffs as effective-dated, sourced data
**Context:** several US tariff programmes changed during 2026 and Amazon adjusted fees mid-year. **Decision:** versioned tables with source URL, verifier and validity; user override always available. **Consequences:** someone must maintain them; stale tables warn loudly.

## ADR-009 No collection that bypasses platform restrictions
**Decision:** licensed APIs, user-authorised access and user imports only. **Consequences:** thinner keyword and review features at launch; lower legal and account risk.

## ADR-010 Server-Sent Events backed by an event table
**Decision:** one-way progress via SSE with replay. **Consequences:** simple reconnects; commands use REST.

## ADR-011 Stripe billing behind an adapter
**Context:** the business is registered in the United States (owner, 2026-12-05). **Decision:** Stripe for payments; entitlements and metering stay in our database. **Consequences:** payments can ship after beta without reworking limits; sales tax handling must be decided before charging. **Rejected for now:** a merchant-of-record provider.

## ADR-012 PostgreSQL as the queue; the worker inside the API by default
**Status:** accepted with the owner's free-resources decision of 2026-12-23; built in milestone 3. Replaces the Celery and Redis parts of ADR-001 and ADR-002.
**Context:** Redis and Celery need Linux containers, which the development machine does not have, and a second store that can disagree with the run state. The product has one owner and a handful of missions at a time.
**Decision:** a table `run_queue` holds one row per unfinished run. A worker claims the next due row with `for update skip locked`, holds it by a lease of 120 seconds renewed at every step, and does one step at a time. By default the worker is a thread started with the API (`HS_WORKER=inline`); it can run as its own process instead.
**Consequences:** nothing to install or pay for; a run and its place in the queue change in one transaction, so no reaper or sweeper is needed. The queue table is the one tenant-related table outside row-level security and therefore holds identifiers and times only. An idle worker looks at the queue once a second, and a worker works on one run at a time, so missions take turns unless more workers are started.
**Revisit if:** many workspaces run missions at once, or steps need to run in parallel within a run.
