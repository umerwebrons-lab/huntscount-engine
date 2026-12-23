# Phased Implementation Roadmap

Durations assume one full-time developer with Claude Code; they are rough and exclude waiting on third-party approvals.

| Milestone | Delivers | Needs | Rough duration | Status |
|---|---|---|---|---|
| P Planning | These documents | | | **Done and approved** |
| M0 Foundation | Sign-up, workspace, isolation, shell, CI | Python | 2 weeks | **Built and verified locally**, CI green on first push; managed sign-in pending ([notes](milestones/m0.md)) |
| M1 Profit Lab | Complete deterministic financial tool | none | 2–3 weeks | **Built and verified locally** on 2026-12-23; returns formula change awaits sign-off ([notes](milestones/m1.md)) |
| M2 Product data | Explorer, ASIN history, watchlists | CSV import and public sources need nothing; live Amazon data needs the owner's own Selling Partner API credentials | 3–4 weeks | **Built 2026-12-23** ([notes](milestones/m2.md)): data-source framework, four free public sources (live tests passed), CSV import, Product Explorer, product pages with history, watchlists, compare, Amazon Selling Partner API adapter. **Open:** the Amazon adapter has never made a real call; it needs the owner's seller account credentials and a successful check |
| M3 Mission engine | Durable runs, budgets, live progress | none; a model key is optional | 3–4 weeks | **Built and verified locally** on 2026-12-23 ([notes](milestones/m3.md)): durable runs on a PostgreSQL queue, limits, cancel, resume, retry, questions that need an answer, live progress, mission form with estimate. Ranking arrived with milestone 4. Not built: the model gateway (optional, deferred). Amazon steps are tested against stand-in answers only |
| M4 Opportunities | Ranked, cited, validated results and report | M2, M3 | 4 weeks | **Built and verified locally** on 2026-12-23 and 2026-12-24 ([notes](milestones/m4.md)): the highest landed cost for each product, a score in eight parts with its range and confidence, evidence behind every sentence, a case against each result, ranked results, a report page and a spreadsheet file; and eleven product rules written from regulators' own pages, which block a regulated kind of product until the mission allows it and give the compliance part of the score its evidence. Scores are uncalibrated judgement, and the rule check is words against rules, not a compliance review. A mission also counts the published recalls of each kind of product and reads three years of public interest in it, when it may call the sources; interest is evidence and a doubt, and scores nothing. **Open:** rules for batteries, radio, clothing flammability and Proposition 65, whose pages could not be read. Sourcing stays unknown until quotes exist (M5). Not built: the model gateway (optional) |
| M5 Beta | Quotes, usage, hardening, deployment | hosting, auth accounts | 2–3 weeks | Not started |
| R1 | Billing, keywords, reviews, innovation, launch planner, government sources | billing entity, USPTO key | 6–8 weeks | |
| R2 | SP-API, trends, licensed providers, calibration | approvals | open | |
| R3 | Chrome extension, scale | policy review | open | |

MVP (M0–M5): about 16 to 20 weeks.

The "Needs" column follows the owner's free-resources decision of 2026-12-23 ([00](00-overview-assumptions-risks.md)): Keepa and a paid model are optional, not required.

## Approval gate

Questions Q1–Q5 in [00](00-overview-assumptions-risks.md) were answered on 2026-12-05. Implementation starts after the owner approves milestone 0 and the prerequisites (Python, Docker) are installed.

## Long lead items to start now

Keepa subscription; Anthropic API account; Google Trends alpha application; written question to Jungle Scout about SaaS use of their API; Amazon developer registration if SP-API is wanted in R2; legal review of terms of service, privacy policy and any SERP or review provider.

## Milestone 0 exit criteria

A new user can sign up and create a workspace locally; cross-tenant tests pass; CI is green; the README startup steps work from a clean clone.
