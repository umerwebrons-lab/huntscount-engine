# Product Requirements Document

## Problem

Amazon private-label research is spread across several tools and spreadsheets. Sellers get large tables of estimates but little help deciding whether a specific opportunity fits their capital, risk tolerance and sourcing options, and rarely see how reliable each number is.

## Product

A research workspace for Amazon.com private-label opportunities with two modes that share the same data and calculations: manual research (search, filter, analyse, compare) and autonomous research missions (an AI director plans and executes research within user constraints and a budget, and returns ranked opportunities with evidence).

## Users

| Persona | Need |
|---|---|
| First-time private-label seller (USD 5k to 25k capital) | A short list that fits budget, with risks explained |
| Operating seller (brand expansion) | Adjacent products, review gaps, margin and cash modelling |
| Agency or sourcing team | Multi-user workspaces, reports, supplier comparison |
| Platform admin | Provider health, usage, cost, rule and fee-table maintenance |

## Principles

1. Every material number shows source, retrieval time, class and confidence.
2. Data classes: `observed`, `provider_estimate`, `platform_estimate`, `user_supplied`, `assumption`, `ai_inference`, `mock`.
3. Missing data is shown as missing. It is never filled with an invented value.
4. Money is computed by tested deterministic code, never by a language model.
5. Estimates are never presented as guaranteed outcomes.
6. Nothing external is committed (outreach, purchase, payment) without explicit approval.

## Modules and priority

P0 = MVP, P1 = first release after MVP, P2 = growth, P3 = later.

| Module | P | MVP scope | Later |
|---|---|---|---|
| Product discovery database | P0 | Filtered search through Keepa Product Finder | Own indexed snapshot, saved screens |
| ASIN analyzer and history | P0 | Price, rank, Buy Box, offer and rating history charts | Variation analysis |
| Search-result (Xray-like) analyzer | P1 | ASIN list paste and analyse in MVP | Licensed SERP provider |
| Sales and revenue estimation | P0 | Ranged estimate with method | Calibrated model |
| Saved products, compare, watchlists | P0 | Save, compare up to 6 | Alerts, change tracking |
| Autonomous research missions | P0 | 4 strategies (see below) | All strategies, AI-proposed strategies |
| Evidence and confidence | P0 | Per-finding citations | Calibration dashboards |
| Opportunity scoring | P0 | Versioned weights and hard gates | Outcome calibration |
| Profit Lab (FBA, FBM, scenarios, sensitivity) | P0 | Full unit economics, 3 scenarios | Portfolio modelling |
| Cash flow and investment | P0 | Monthly model, peak capital, recovery | Multi-reorder optimisation |
| Supplier quotes | P0 | Manual entry and CSV import, comparison | Directory integrations |
| Research report | P0 | Structured report, HTML and PDF | Templates, branding |
| Usage and cost view | P0 | Per-mission provider and model cost | Forecasts |
| Workspaces and roles | P0 | Organisation, invite, 4 roles | SSO |
| Keyword research | P1 | CSV import and clustering | Reverse ASIN via licensed source or Brand Analytics |
| Niche finder | P1 | Cluster of discovered products | Continuous niche index |
| Review intelligence | P1 | Imported reviews: themes and complaints | Licensed review provider |
| Product innovation | P1 | Ideas tied to complaint evidence | Concept briefs |
| Compliance and IP screening | P0 (rules), P1 (APIs) | Category rules and manual checklist | USPTO, CPSC connectors |
| Launch planner | P1 | In report as outline | Task plan, budget tracking |
| Competitor tracking | P1 | Watchlist refresh | Alerts |
| Cross-platform trends | P2 | Manual import | eBay, Trends alpha, others as approved |
| Inventory and reorder forecasting | P2 | Reorder point calculator in Profit Lab | SP-API inventory |
| Subscriptions and billing | P1 | Entitlements and metering in MVP; payments after | Plans, invoices |
| Admin console | P1 | Fee and tariff tables, provider health | Full |
| Chrome extension | P3 | None | Requires policy review |

## MVP strategies

High demand with weak competition; review gap (needs imported reviews, otherwise rating-based screen labelled as weak); micro-niche; accessories and replacement parts.

## Research mission inputs

Capital available (USD), objective, risk tolerance (low, medium, high), included and excluded categories, price band, target contribution margin after ads, maximum lead time, sourcing preference (any, domestic, specific countries), fulfilment (FBA, FBM), research depth (quick, standard, deep), maximum research spend.

## MVP acceptance criteria

| ID | The user can | Verified by | Milestone |
|---|---|---|---|
| AC1 | Register and create a workspace | E2E; cross-tenant test | M0 |
| AC2 | Configure an authorised product data provider | Key stored encrypted; connection test against real provider | M2 |
| AC3 | Search and filter real Amazon US product data | Live check with real key | M2 |
| AC4 | Open an ASIN and inspect history | Charts match provider payload | M2 |
| AC5 | Save and compare products | E2E | M2 |
| AC6 | Create an autonomous research mission | E2E | M3 |
| AC7 | Set budget and constraints | Constraint violation tests | M3 |
| AC8 | Discover and rank opportunities | Live mission run | M4 |
| AC9 | Review evidence and confidence | No uncited material claim | M4 |
| AC10 | Calculate profitability with adjustable assumptions | Golden tests | M1 |
| AC11 | Review sourcing estimates or entered quotes | E2E | M5 |
| AC12 | Generate a structured research report | Report schema test and review | M4 |
| AC13 | Cancel, retry and resume runs | Fault-injection tests | M3 |
| AC14 | View usage and estimated execution cost | Ledger reconciles with provider usage | M5 |

The MVP works with only Keepa and a model provider configured. Without Keepa, imports, Profit Lab and quotes still work. Without a model provider, all manual features work.

## Non-functional targets

| Area | Target |
|---|---|
| Profit Lab recalculation | p95 under 300 ms |
| Cached ASIN page | p95 under 2 s |
| Mission progress latency | under 3 s from step change |
| Availability (post-beta) | 99.5% monthly |
| Recovery | RPO 15 minutes, RTO 4 hours |
| Accessibility | WCAG 2.2 AA for core flows |

## Success measures

Time from mission start to a reviewed shortlist; share of report claims with valid citations (target 100% of material claims); estimate error against authorised actual sales once available; weekly active workspaces; research cost per accepted opportunity.

## Out of scope

Non-US marketplaces, listing creation or publishing, ad campaign management, automated purchasing or outreach, legal or tax advice.
