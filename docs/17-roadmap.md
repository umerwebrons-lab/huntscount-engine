# Phased Implementation Roadmap

Durations assume one full-time developer with Claude Code; they are rough and exclude waiting on third-party approvals.

| Milestone | Delivers | Needs | Rough duration | Status |
|---|---|---|---|---|
| P Planning | These documents | | | **Done and approved** |
| M0 Foundation | Sign-up, workspace, isolation, shell, CI | Python | 2 weeks | **Built and verified locally**; managed sign-in and a first CI run pending ([notes](milestones/m0.md)) |
| M1 Profit Lab | Complete deterministic financial tool | none | 2–3 weeks | Not started |
| M2 Product data | Explorer, ASIN history, watchlists | Keepa key | 3–4 weeks | Not started |
| M3 Mission engine | Durable runs, budgets, live progress | Anthropic credentials | 3–4 weeks | Not started |
| M4 Opportunities | Ranked, cited, validated results and report | M2, M3 | 4 weeks | Not started |
| M5 Beta | Quotes, usage, hardening, deployment | hosting, auth accounts | 2–3 weeks | Not started |
| R1 | Billing, keywords, reviews, innovation, launch planner, government sources | billing entity, USPTO key | 6–8 weeks | |
| R2 | SP-API, trends, licensed providers, calibration | approvals | open | |
| R3 | Chrome extension, scale | policy review | open | |

MVP (M0–M5): about 16 to 20 weeks.

## Approval gate

Questions Q1–Q5 in [00](00-overview-assumptions-risks.md) were answered on 2026-12-05. Implementation starts after the owner approves milestone 0 and the prerequisites (Python, Docker) are installed.

## Long lead items to start now

Keepa subscription; Anthropic API account; Google Trends alpha application; written question to Jungle Scout about SaaS use of their API; Amazon developer registration if SP-API is wanted in R2; legal review of terms of service, privacy policy and any SERP or review provider.

## Milestone 0 exit criteria

A new user can sign up and create a workspace locally; cross-tenant tests pass; CI is green; the README startup steps work from a clean clone.
