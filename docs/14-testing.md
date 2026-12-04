# Automated Testing Strategy

| Layer | Tool | Covers | Gate |
|---|---|---|---|
| Unit | Pytest, Vitest | finance, scoring, state transitions, adapters' mapping | every PR |
| Property | Hypothesis | finance invariants (more cost never raises profit; no float drift), scoring bounds, gate dominance | every PR |
| Golden | Pytest | hand-verified financial cases, starting with the example in 09 | every PR |
| Integration | Pytest with real Postgres and Redis | repositories, RLS, queue, migrations | every PR |
| Isolation matrix | Pytest | every endpoint × foreign tenant × role | every PR |
| Provider contract | Recorded fixtures per PR; live suite with real key nightly in staging | schema drift, errors, quotas | live pass required for `verified_live` |
| Workflow resilience | Pytest | worker kill, duplicate delivery, cancel mid-step, resume, budget exhaustion | every PR |
| Agent evals | Eval harness with recorded evidence packs | citation validity, no invented numbers, injection resistance, constraint adherence | on prompt or model change |
| E2E | Playwright | the 14 acceptance criteria | staging |
| Accessibility | axe in Playwright | core screens | staging |
| Performance | k6 or Locust | search, calculate, SSE | before release |
| Security | dependency, secret, static scans | | every PR |

## Rules

- Fixtures are labelled mock and never mixed into live data. Provider fixtures are stored only as the licence permits; prefer synthetic payloads with the real shape.
- Default CI makes no paid external calls.
- Coverage floors: finance and scoring 95% branch; elsewhere 80% lines. Coverage is a floor, not the goal.
- A bug fix starts with a failing test.

## Definition of done (every milestone)

Tests, types and lint pass; migrations validated; security implications reviewed; UI checked in both themes at desktop and tablet widths with no console errors; docs and roadmap updated; blockers listed; startup steps reproduced from a clean checkout; coherent commits. Integrations are marked done only after a live check, otherwise `awaiting_credentials`.
