# Overview, Assumptions, Ambiguities and Risks

Status: planning draft, awaiting owner review. Research date: 2026-12-05. No application code exists yet.

## Document map

| # | Document |
|---|---|
| 01 | [Product requirements](01-prd.md) |
| 02 | [Competitor feature gap](02-competitor-gap.md) |
| 03 | [Data providers: capability and licensing](03-data-providers.md) |
| 04 | [Technical architecture](04-architecture.md) |
| 05 | [Database design](05-database.md) |
| 06 | [API contracts](06-api-contracts.md) |
| 07 | [Agent specifications](07-agents.md) |
| 08 | [Research workflow state machine](08-workflow-state-machine.md) |
| 09 | [Financial calculations](09-financial-spec.md) |
| 10 | [Opportunity scoring](10-scoring-spec.md) |
| 11 | [UI/UX information architecture](11-ux-ia.md) |
| 12 | [Security threat model](12-threat-model.md) |
| 13 | [Infrastructure and deployment](13-infrastructure.md) |
| 14 | [Testing strategy](14-testing.md) |
| 15 | [Backlog](15-backlog.md) |
| 16 | [Operating costs](16-operating-costs.md) |
| 17 | [Roadmap](17-roadmap.md) |
| 18 | [Architecture decision records](18-adrs.md) |

## Findings that shape the plan

1. **Keepa can be the data backbone.** Its API terms (section 18(7)) allow storing, caching, displaying to customers, deriving analyses and training models. Reselling the raw data or exposing it through our own API or bulk export is prohibited without written consent.
2. **Review text has no clean source.** Keepa supplies rating and review-count history, not review text. Amazon is reported to require sign-in for most reviews. The MVP uses user-supplied imports.
3. **Search volume has no clean low-cost source.** Brand Analytics needs a brand-registered seller; Jungle Scout's licence restricts sharing with third parties. The MVP uses imports and clearly labelled proxies.
4. **Tariffs are changing quickly.** Several regimes changed during 2026, including as recently as November. Rates must be effective-dated data confirmed by the user, never constants in code.
5. **Data throughput limits mission speed.** On Keepa's entry plan (20 tokens per minute) a standard mission may take tens of minutes. A multi-user launch needs the 250 tokens per minute tier.

## Assumptions (change any of these)

| ID | Assumption |
|---|---|
| A1 | Product name is "Hunt Scout Engine AI" (the later of the two names given). Repo: `huntscout-engine`. |
| A2 | Target users are private-label sellers selling on Amazon.com; UI in English; currency USD (supplier quotes may be in other currencies with a recorded FX rate). |
| A3 | A small team (1 to 3 developers working with Claude Code) builds it. |
| A4 | The business can contract with Keepa as an entrepreneur (the API is not offered to consumers). |
| A5 | Initial hosting is a single-region US deployment. |
| A6 | Users may bring their own provider keys (BYOK); a platform Keepa key is also supported. |
| A7 | No automated supplier outreach, purchasing or payments on a user's behalf in any planned phase without explicit per-action approval. |

## Ambiguities to resolve

| ID | Question | Default used until answered |
|---|---|---|
| Q1 | Which country is the operating business registered in? Decides Stripe eligibility and tax handling. | Billing behind an adapter; Stripe first, a merchant-of-record provider as fallback. |
| Q2 | Platform-paid data (our Keepa key) or BYOK only at launch? | Both supported; beta runs BYOK. |
| Q3 | Subscription price points and quotas? | Placeholder entitlements, no public prices. |
| Q4 | Is the founder brand-registered (would allow real Brand Analytics testing)? | No. |
| Q5 | Monthly budget ceiling for data and model spend during development? | Keepa entry plan, model spend capped at USD 100/month. |

## Top risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Sales estimates are inaccurate and users over-invest | High | High | Ranges, confidence, method disclosure, conservative scenario shown first, calibration later |
| Provider changes price or terms | Medium | High | Adapter layer, per-field licence metadata, deletion job for terminated providers |
| LLM states unsupported facts | Medium | High | Numbers come only from tools; claims must cite evidence IDs; independent validation; rejection on missing citation |
| Prompt injection from listings, reviews, supplier text | High | Medium | Untrusted-content isolation, no write tools for agents that read external text |
| Compliance screening read as legal clearance | Medium | High | Screening only; no "cleared" status; professional review prompts |
| Scope too large for team | High | High | Vertical slices, MVP limited to the 14 acceptance criteria |
| Amazon agent and automation rules | Medium | High | No automated access to Amazon websites; licensed APIs and user-authorised SP-API only |

## Blockers for implementation

| Blocker | Needed from | Blocks |
|---|---|---|
| Python is not installed on the development machine | Owner (install Python 3.13+) | Backend |
| Docker is not installed | Owner (Docker Desktop with WSL2) | Local Postgres, Redis, Celery |
| Keepa API key | Owner (EUR 49/month entry plan) | Live product data |
| Anthropic API credentials | Owner | Live AI missions |
| Managed auth account | Owner | Production sign-in |
| Billing account (see Q1) | Owner | Paid subscriptions |
| Approval of this plan and milestone 0 | Owner | Production code |
