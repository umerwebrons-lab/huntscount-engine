# Hunt Scout Engine AI

Amazon US private-label research SaaS. Current phase: **milestone 4 built; milestone 5 (suppliers and quotes) is next** (`docs/milestones/m4.md`): research missions run as durable background work (PostgreSQL queue, limits, cancel, resume, retry, questions that need an answer, live events), screen the catalog, then score what fits (the highest landed cost, eight dimensions, range and confidence), argue against each result, and write a report. Each product's name and category are matched against a versioned rule set (`modules/compliance`), and a regulated kind is blocked unless the mission allows it. All by fixed rules: no model. A standard or deep mission counts the published recalls of each kind of product, by words worked out from its name, once the recalls source has answered a check in the workspace. It also reads three years of Wikipedia page views for each kind named by two words, under the same condition for the page-views source: evidence and a doubt about seasonal sales, never a score. Page views are interest, not demand: never describe them as sales or search volume. The rule check is word matching, not a compliance review: never describe a product as cleared or compliant. The scoring profile is uncalibrated judgement: never describe a score as validated. The Amazon adapter has never made a real call (no credentials): never describe it, or a mission step that uses it, as working or verified.

Owner decision 2026-12-23: **free resources only** (details in `docs/00-overview-assumptions-risks.md`). Paid data providers, paid model APIs, Redis, Celery and billing are optional extras, never requirements.

Start with `docs/00-overview-assumptions-risks.md`, then read only the document relevant to the task. Backlog: `docs/15-backlog.md`. Roadmap and status: `docs/17-roadmap.md`.

## Non-negotiable rules

- Never fabricate research results, quotes, test results, integration status or production readiness.
- A provider is `verified_live` only after a real call from that workspace; otherwise `unverified`, `failing`, `awaiting_credentials`, `manual_import`, `planned` or `disabled`.
- Verify official docs and licence terms before building a connector; update `docs/03-data-providers.md`.
- A product rule is written only from the regulator's own page, read first, with the page and the date kept in the rule. A page that cannot be read gives a gap, never a rule from memory. A changed rule is a new rule-set version.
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

Next.js web; FastAPI modular monolith; PostgreSQL, pgvector, SQLAlchemy, Alembic; background work on a PostgreSQL-backed queue; custom durable orchestrator that completes a mission with no model; optional model gateway (any OpenAI-compatible endpoint, or Anthropic). `finance` and `scoring` are pure. A product's cost limit is worked out by running the finance engine (`research/economics.py`), never by a second set of fee sums. Every sentence a mission writes cites stored evidence by key, and a citation that does not resolve removes the sentence. Only `providers` calls data vendors; only `gateway` calls model vendors.

Web: money arrives as text. The browser never calculates a financial result; it only formats the server's figures (`apps/web/src/lib/decimal.ts`), shortening some for display (whole dollars, one-decimal percentages). Charts may use floats for positions and axis labels only.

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

Windows 11 host without Docker; local PostgreSQL is a portable build in `.tools/`. Commands: `.\dev.cmd setup|db-start|db-stop|api|web|check`. Web runs on port 3100. Browser tests: `npm run build` then `npm run e2e` in `apps/web`, with the API and web terminals stopped. Missions: the worker runs inside the API (`HS_WORKER=inline`); API tests set `HS_WORKER=off` and drive the engine step by step (`engine.work_once`), so no test depends on timing. No test may reach the network: API tests install a mock transport (`tests/conftest.py`), browser tests stub the lookup routes. Real calls to data sources are opt-in: `HS_LIVE_TESTS=1 pytest tests/test_live_providers.py`. Outbound requests never carry the owner's name, email or project details; `HS_HTTP_CONTACT` is the only way a contact is sent.
