# Architecture Decision Records

All **Proposed** until the owner approves.

## ADR-001 Modular monolith with separate workers
**Context:** small team, many modules, long-running research. **Decision:** one API codebase with enforced module boundaries; Celery workers scale separately. **Consequences:** simple deploys and transactions; boundaries need discipline and import checks. **Rejected:** microservices (operational cost without a scaling need).

## ADR-002 Custom durable orchestrator instead of LangGraph
**Context:** runs need budgets, approvals, idempotency, tenant isolation, audit and resume, all of which are domain data we must store anyway. The flow is a staged DAG chosen by one director. **Decision:** a small state machine on PostgreSQL with Celery. **Consequences:** we own recovery logic and must test it hard; no second source of truth. **Revisit if:** graphs become deeply dynamic or we need features we are re-implementing.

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
