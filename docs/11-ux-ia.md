# UI/UX Information Architecture

Desktop-first research workspace, responsive down to tablet; phone supports reading reports and run status. Dark and light themes from design tokens.

## Navigation

| Group | Screens | Phase |
|---|---|---|
| Home | Dashboard | MVP |
| Research | AI Research Center (MVP), Product Explorer (MVP), ASIN Intelligence (MVP), Watchlists (MVP), Niche Finder (P1) | |
| Intelligence | Keyword (P1), Competitor (P1), Review (P1), Market Trends (P2) | |
| Build | Profit Lab (MVP), Supplier Hub (MVP), Compliance Center (MVP basic), Product Innovation (P1), Launch Planner (P1) | |
| Output | Reports (MVP) | |
| Settings | Team (MVP), Integrations (MVP), Billing and Usage (MVP usage), Admin Console (platform staff) | |

Screens not yet built are not shown as working features.

## Core screens

- **Dashboard:** active runs, recent opportunities, provider health, usage this period, next actions.
- **Research Center:** mission form with cost and duration estimate; run view with stage timeline, agent status, live log, strategy revisions with reasons, approval cards, budget meter, cancel, retry, resume.
- **Opportunity detail:** score and range, confidence, gates, tabs for Evidence, Market, Competition, Financials, Sourcing, Compliance, Validation (the case against).
- **Product Explorer:** filter rail, virtualised table, column chooser, saved filters, token cost preview, bulk save and compare.
- **ASIN Intelligence:** summary, history chart with series toggles and range brush, offers, estimate with method.
- **Profit Lab:** inputs left, results right, scenario columns, cost waterfall, tornado, cash curve, break-even.
- **Supplier Hub:** suppliers, quotes with tiers, normalised comparison at a chosen quantity.
- **Integrations:** each provider with state badge, what it unlocks, key entry, test, last success.

## Standard states

| State | Treatment |
|---|---|
| Empty | Explains what the screen does and one primary action |
| Loading | Skeletons matching layout |
| Partial | Banner naming what is missing and why; affected cells show "—" with reason |
| Error | Plain cause, retry, request ID |
| Not connected | What the integration enables, and a manual import alternative |
| Stale | Age badge and refresh with cost |
| Mock | Persistent striped banner and `DEMO` tag on every value; never in production |

## Evidence display

A shared `Metric` component renders value, range, class icon with text label, confidence band and a popover with source, time, method and evidence link. Colour is never the only signal.

## Design system

Inter or similar with tabular numerals; 4 px spacing grid; semantic tokens for surface, text, border, accent, positive, caution, critical; colour-blind-safe chart palette; WCAG 2.2 AA; full keyboard operation of tables and dialogs; reduced-motion respected.

## Key flow

Sign up → create workspace → connect Keepa (or skip to import and Profit Lab) → new mission → review estimate → run → shortlist → opportunity detail → adjust assumptions → add quote → generate report.
