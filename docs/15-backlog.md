# Prioritized Implementation Backlog

Sizes: S ≤ 1 day, M 2–3 days, L 4–7 days of focused work with Claude Code assistance. Estimates are rough.

## M0 Foundation

| ID | Story | Size | AC |
|---|---|---|---|
| B001 | Repo scaffold, Docker Compose, config, health checks | M | |
| B002 | CI pipeline with lint, types, tests, scans | S | |
| B003 | Database base, Alembic, RLS harness, isolation test framework | M | |
| B004 | Auth integration (local dev issuer, managed provider adapter) | M | AC1 |
| B005 | Organisations, roles, invitations, audit log | M | AC1 |
| B006 | App shell, themes, navigation, standard states, `Metric` component | M | |

## M1 Profit Lab (needs no external credentials)

| ID | Story | Size | AC |
|---|---|---|---|
| B101 | Money types and landed cost engine with golden and property tests | M | AC10 |
| B102 | Amazon fee, advertising, returns, profit levels, FBA and FBM | M | AC10 |
| B103 | Scenarios, sensitivity, break-even | M | AC10 |
| B104 | Cash flow, capital, inventory formulas | M | AC10 |
| B105 | Versioned fee and tariff tables with admin entry | M | |
| B106 | Profit Lab UI with charts and saved scenarios | L | AC10 |

## M2 Product data

| ID | Story | Size | AC |
|---|---|---|---|
| B201 | Provider framework: registry, credentials, limits, breaker, ledger | L | AC2 |
| B202 | Keepa spike: tokens, fields, limits; record findings | M | |
| B203 | Keepa adapter and live contract tests | L | AC2, AC3 |
| B204 | Product Explorer | L | AC3 |
| B205 | ASIN page with history charts and ranged sales estimate | L | AC4 |
| B206 | Watchlists and compare | M | AC5 |
| B207 | CSV import framework | M | |

## M3 Mission engine

| ID | Story | Size | AC |
|---|---|---|---|
| B301 | State machine, leases, events, SSE | L | AC13 |
| B302 | Model gateway with schemas, budgets, usage | L | AC14 |
| B303 | Mission form, estimate, run view | L | AC6, AC7 |
| B304 | Cancel, retry, resume with fault tests | M | AC13 |
| B305 | Director with termination and approvals | L | AC7 |

## M4 Opportunities and reports

| ID | Story | Size | AC |
|---|---|---|---|
| B401 | Discovery, demand and competition metrics and agents | L | AC8 |
| B402 | Evidence, claims, citation validation | M | AC9 |
| B403 | Scoring engine and gates; compliance rules | L | AC8 |
| B404 | Validation agent and eval harness | L | AC9 |
| B405 | Opportunity UI and report generation with PDF | L | AC12 |

## M5 Sourcing, usage and beta hardening

| ID | Story | Size | AC |
|---|---|---|---|
| B501 | Suppliers, quotes, tiers, comparison into finance | M | AC11 |
| B502 | Usage and cost dashboard, entitlements | M | AC14 |
| B503 | Data export and deletion, provider-termination deletion job | M | |
| B504 | Deployment, monitoring, backup and restore drill | L | |
| B505 | Security review and full acceptance pass | M | all |

## P1 and later (ordered)

Billing payments; keyword import and clustering; review import and complaint mining; innovation briefs; launch planner; USPTO, CPSC and HTS connectors; competitor alerts; niche index; SP-API (own-account data, Brand Analytics); trend sources as approved; licensed SERP and review provider after legal review; score calibration; inventory forecasting; Chrome extension.
