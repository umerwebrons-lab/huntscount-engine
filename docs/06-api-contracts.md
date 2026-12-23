# API Contracts

Base path `/api/v1`. JSON. OpenAPI generated from FastAPI is the source of truth once code exists; this document defines intent.

## Conventions

- Auth: bearer token from the managed auth provider. Organisation from `X-Org-Id`, verified against membership server-side.
- Money and rates are **strings** (`"29.99"`, `"0.15"`).
- Timestamps are RFC 3339 UTC.
- Cursor pagination: `?cursor=&limit=` → `{items, next_cursor}`.
- `Idempotency-Key` on POSTs that spend money or start work. Built for `POST /missions`, where it is optional (8 to 80 characters): the same key returns the first mission instead of starting a second.
- Errors use problem details: `{type, title, status, detail, code, request_id, errors[]}`.
- Another tenant's resource returns 404.

## Value envelope

```json
{"value":"1200","low":"700","high":"1900","unit":"units/month",
 "data_class":"platform_estimate","confidence":0.45,"method":"rank_drop_v1",
 "source":{"provider":"keepa","retrieved_at":"2026-12-05T10:00:00Z","evidence_id":"…"}}
```

`value: null` with `unavailable_reason` expresses missing data.

## Endpoints

| Method and path | Purpose | Min role |
|---|---|---|
| GET /me ; POST /organizations | Identity, workspace | any |
| GET/POST/PATCH/DELETE /members, /invitations | Team | admin |
| GET /providers | Every source with its state for this workspace, last real call and calls in 30 days (built) | viewer |
| PUT/DELETE /providers/{key}/credential | Set or remove a credential: encrypted at rest, write-only, never returned (built; used by `amazon_sp_api`) | admin |
| POST /providers/{key}/test | Makes a real call and records the outcome (built) | admin |
| GET /lookups/tariff?q= ; GET /lookups/recalls?q= | US tariff lines for a code or words; recalls by product name (built) | researcher |
| GET /lookups/interest?q= or ?article= ; GET /lookups/fx?base=&quote= | Three years of Wikipedia page views with a seasonal index, and `left_out` for a newest month the source had not finished counting; a daily reference exchange rate (built) | researcher |
| GET /products?q=&category=&watchlist=&min_price=…&sort=&dir=&limit=&offset= | One page of the workspace's catalog, with the total and the list of categories. Filters: price, rating, reviews and rank ranges, minimum units and revenue a month, maximum sellers. A filter on a figure leaves out products without it; unknown figures sort last (built) | viewer |
| GET /products/{asin} | The product, each current figure with its date, source and data class, and every dated reading oldest first (built) | viewer |
| POST /products ; PATCH/DELETE /products/{asin} | Add by ASIN; change title, brand, category, note, size and weight; delete with its history (built) | researcher |
| POST /products/{asin}/snapshots | Record figures for a date. The same date and source name again replaces them (built) | researcher |
| POST /products/{asin}/refresh | Reads the item through the workspace's own Amazon account and records today's reading; answers with the product, its history and notes on what was and was not read. 409 `awaiting_credentials` when not connected; 404 `not_found_at_source` when Amazon has no such item (built, not proven live) | researcher |
| GET /amazon/search?q= | Keyword search of Amazon's catalog through the workspace's own account: the first 20 items, each marked if already tracked, in the lookup envelope (built, not proven live) | researcher |
| GET /watchlists | Lists with their product counts (built) | viewer |
| POST /watchlists ; PATCH/DELETE /watchlists/{id} ; PUT/DELETE /watchlists/{id}/items/{asin} | Manage lists and their products (built) | researcher |
| POST /imports/preview | Reads a file's columns and suggests which field each fills. Stores nothing (built) | researcher |
| POST /imports ; GET /imports | Import a file with its column matching, source name and date; the 20 most recent imports with their problem reports (built) | researcher ; viewer |
| POST /missions/estimate | What a mission with this body would do now: products that fit today, products left out by reason, stages, and ranges for steps, calls and seconds; `blockers` when it could not start; `ranking` with how many of the products that fit would be ranked, what stops ranking, the regulated kinds that would be blocked (`blocked_kinds`: key, label, count), and the planning figures left to defaults. Starts and stores nothing (built) | researcher |
| POST /missions | Creates the mission and starts its first run; answers 201 with the mission and its runs. 409 `mission_blocked` when it could do nothing (built) | researcher |
| GET /missions ; GET /missions/{id} | The newest 100 missions, each with its runs newest first (built) | viewer |
| DELETE /missions/{id} | Deletes a mission with its runs. 409 `run_active` while a run is unfinished (built) | researcher |
| GET /runs/{id} | The run with its steps, questions, constraint changes, limits, what was used and `last_seq` (built) | viewer |
| GET /runs/{id}/events | Server-Sent Events, below (built) | viewer |
| POST /runs/{id}/cancel | 409 `run_finished` when there is nothing to cancel (built) | researcher |
| POST /runs/{id}/resume | A paused run continues with raised limits (409 `limit_lowered`); a failed, cancelled or partly completed run gets a new attempt (409 `not_latest`, `not_resumable`) (built) | researcher |
| POST /steps/{id}/retry | New attempt for a step that failed finally (409 `step_not_failed`, `run_active`) (built) | researcher |
| POST /runs/{id}/approvals/{approval_id} | `{decision: approve or reject, note}` on a proposed constraint change (409 `already_decided`, `approval_expired`) (built) | researcher |
| GET /compliance/rules | The rule set products are checked against: each rule with its regulator, the page it was written from, the day it was read, what the page says it covers and requires, and whether it blocks; the gaps the set has no rule for; and how a product is matched. The same for every workspace (built) | viewer |
| GET /runs/{id}/opportunities | What the run found: ranked results best first, then those that need more evidence, then those left out. Each with score, lowest and highest, confidence, verdict, highest landed cost, the reason it is not ranked, and its doubts counted by weight. Also the scoring profile and the counts by status (built) | viewer |
| GET /opportunities/{id} | One result whole: the parts of its score with the figures behind each, gates, the cost limit and its breakdown, findings, the case against, what would change it, the plan, and its evidence (built) | viewer |
| GET /opportunities/{id}/evidence | The evidence alone, in the order it was gathered (built) | viewer |
| GET /runs/{id}/report | The run as one document, `schema_version` 1: what the report is not, what was asked, ranked and unranked results, notes. Read from what the run stored; nothing is scored again. 409 `report_not_ready` unless the run completed, fully or with gaps (built) | viewer |
| GET /runs/{id}/report/csv | The same results as a UTF-8 file with a byte order mark and a download name. A cell that starts with `=`, `+`, `-`, `@`, a tab or a carriage return gets a leading apostrophe (built) | viewer |
| POST /finance/calculate | Stateless calculation (built) | viewer |
| POST /finance/scenarios | Conservative, base and optimistic cases (built) | viewer |
| POST /finance/sensitivity ; POST /finance/cashflow | One-driver ranges, break-even levels, optional two-driver grid; cash timeline and budget check (built) | viewer |
| POST /finance/risk ; POST /finance/inventory | Seeded simulation; safety stock and reorder point (built) | viewer |
| POST /finance/fees ; GET /finance/reference?as_of= | Fees from the workspace's tables for a package, price and category; what can be looked up today (built) | viewer |
| GET /scenarios ; GET /scenarios/{id} | Saved scenarios (built). Linked to an opportunity from milestone 4 | viewer |
| POST /scenarios ; PUT/DELETE /scenarios/{id} | Save, change, delete (built) | researcher |
| GET /reference-tables ; GET /reference-tables/{id} ; GET /reference-templates | Fee and customs tables, and the shipped draft templates (built) | viewer |
| POST /reference-tables ; PUT/DELETE /reference-tables/{id} ; POST /reference-tables/{id}/verify, /retire ; POST /reference-templates/{slug}/import | Manage tables. Only drafts can be changed or deleted (built) | admin |
| CRUD /suppliers, /quotes ; POST /quotes/compare | Sourcing | researcher |
| POST /runs/{id}/reports ; GET /reports/{id} ; GET /reports/{id}/export?format=pdf | Not built, and not planned as written: the report is `GET /runs/{id}/report` above, and a PDF is the report page printed from the browser | |
| GET /usage?from=&to=&group_by= | Usage and cost | viewer |
| GET /billing ; POST /billing/checkout | Subscription | owner |
| POST /webhooks/billing | Signature-verified | none (signature) |
| POST /organization/export ; DELETE /organization | Data rights | owner |
| /admin/providers | Platform staff. Fee and tariff tables moved to /reference-tables, owned by each workspace | platform_admin |

## Lookups

Every lookup answers in the same envelope. `cached: true` means the answer came from this workspace's saved copy and `retrieved_at` is when it was really fetched.

```json
GET /api/v1/lookups/tariff?q=8205.51.30
{"source": {"provider": "usitc_hts", "name": "US tariff schedule (USITC)",
            "url": "https://hts.usitc.gov/search?query=8205.51.30",
            "retrieved_at": "2026-12-23T15:08:21Z", "cached": false},
 "data_class": "observed",
 "caveats": ["Additional duties ... are not in this data. ...", "Choosing the tariff line ... is a legal classification. ..."],
 "result": {"query": "8205.51.30", "release": "Revision 24 (2026)", "total": 3,
            "lines": [{"hts": "8205.51.30", "description": "Other (including parts)", "general": "3.7%",
                       "general_rate": "0.037", "inherited_from": null, "additional_rate": null,
                       "see_also": [], "units": [], "footnotes": [], "special": "...", "other": "40%", "indent": 4}]}}
```

`general_rate` is a fraction as text, and `null` when the published rate is not a plain percentage. `additional_rate` is set only on a Chapter 99 heading that adds a percentage. The interest lookup adds `alternatives` (other matching articles) and `seasonality_class: "derived"`.

Errors: `404 not_found_at_source` (the source has nothing by that name), `502 source_unavailable` (it failed; the failed call is still logged and the source shows as failing), `429 too_many_lookups` (30 real calls a minute per source), `409 no_live_check` or `no_credential_needed` on a source that has none.

## Create mission

```json
POST /api/v1/missions            (Idempotency-Key: optional)
{"name":"Kitchen under 15k","depth":"standard",
 "constraints":{"capital_usd":"15000","risk_tolerance":"low",
  "categories_include":["Home & Kitchen"],"categories_exclude":["Grocery"],
  "price_min":"18","price_max":"60","target_margin_after_ads":"0.18",
  "max_lead_days":60,"sourcing":"any","fulfilment":"FBA",
  "keywords":["garlic press"]},
 "limits":{"provider_calls":20,"minutes":10,"steps":40}}
```

`POST /missions/estimate` takes the same body. Money and rates are strings; a JSON float is refused. `constraints` also accepts `objective`, `sourcing_countries`, `ads_share`, `return_rate`, `first_order_units` (1 to 1,000,000), `landed_cost_share` and `allow_regulated` (at most 30 keys of the regulated kinds listed by `GET /compliance/rules`; any other key is refused with 422). `limits` is optional and each part of it too; without it the depth decides. `keywords` are search words for Amazon's catalog, at most 5, used only by a standard or deep mission in a workspace whose Amazon account is connected.

A mission screens with `categories_include`, `categories_exclude`, `price_min` and `price_max`, searches with `keywords`, and scores with `capital_usd`, `target_margin_after_ads`, `ads_share` (default 0.12), `return_rate` (default 0.05), `first_order_units` (default 500) and `risk_tolerance` (how much thin evidence costs a result's place in the order). `landed_cost_share` is the owner's own guess: it is shown beside the cost limit and changes no score. `fulfilment` must be `FBA` for anything to be ranked. A product of a regulated kind is ranked only when its kind is in `allow_regulated`, which is empty by default. A standard or deep mission also searches the published recalls for each kind of product that fits, one call for each kind, once the recalls source has answered a check in the workspace. The run's `counts.recall_searches` says how many searches it made, and a result's `detail.recalls` holds the words, the count and the newest three. It also reads three years of public interest for each kind named by two words: two calls at most for each kind, once the page-views source has answered a check. `counts.interest_lookups` says how many readings it made, and a result's `detail.interest` holds the words, the article, the months, the seasonal index, the busiest months, the change in a year and any month left out; it is `null` when nothing was read, and has `article: null` when no article has that name. Interest changes no score. `max_lead_days`, `sourcing`, `sourcing_countries` and `objective` are stored and have no effect yet.

## SSE events

Built: `run.status`, `step.started`, `step.completed`, `step.failed`, `strategy.revised`, `approval.required`, `approval.decided`, `budget.updated`. Not sent: `step.progress`, `opportunity.updated` (results are written in one step and read when the run has its result).

Each event: `id` = per-run sequence number, `event` = its type, `data` = `{run_id, seq, at, payload}`. A client reconnects with `Last-Event-ID` (or `?after=`) and receives everything after that number, oldest first. When the run has finished and every event has been sent, the stream sends `event: end` and closes. An open stream sends a comment line every 15 seconds and closes itself after 10 minutes; the client reconnects, and membership is checked again.

## Calculate

```json
POST /api/v1/finance/calculate
{"fulfilment":"FBA","price":"29.99","order_qty":1000,
 "unit":{"manufacturing":"5.00","packaging":"0.60","prep":"0.25"},
 "shipment":{"freight_insurance":"1100","brokerage":"150","inspection":"300","mpf":"33.58","hmf":"7.00"},
 "duty":{"ad_valorem_rate":"0.40","source":"user_assumption"},
 "amazon":{"referral_rate":"0.15","referral_min":"0.30","fulfilment_fee":"5.00","storage_per_unit":"0.12","inbound_per_unit":"0.30"},
 "returns":{"rate":"0.05","resellable_share":"0.50","processing_fee":"0"},
 "ads":{"tacos":"0.12"},"launch_fixed":"3000"}
```

Response contains `landed_unit_cost`, `contribution_pre_ad`, `contribution_after_ad`, `margin_after_ad`, `breakeven_tacos`, `breakeven_units`, `unit_roi`, `order_cost`, `period` (when monthly volume is given), `warnings[]`, `engine_version`, `fee_table_version`, an itemised `breakdown[]`, and `precise` with the per-unit values at four places. Headline money is rounded to cents and rates to four places, half-up. A JSON number where money is expected is refused with the field name: money is always a string.

## Other finance requests

```json
POST /api/v1/finance/scenarios    {"input": {calculate body}, "scenarios": {optional}}
POST /api/v1/finance/sensitivity  {"input": {calculate body},
                                   "grid": {"x":"price_pct","x_values":["-0.1","0"],"y":"tacos_points","y_values":["0","0.05"]}}
POST /api/v1/finance/cashflow     {"flow": {"calc": {calculate body}, "units_per_period":"300", "horizon":12, "available_capital":"15000"}}
POST /api/v1/finance/risk         {"calc": {calculate body}, "iterations":2000, "seed":1, "cashflow": {optional flow}}
POST /api/v1/finance/fees         {"package":{"length_in":"10","width_in":"6","height_in":"2","weight_lb":"1.2"},
                                   "price":"25","category":"home_kitchen"}
POST /api/v1/scenarios            {"name":"Garlic press",
                                   "state": {"calc": {calculate body}, "cashflow": {optional}, "form": {screen-only fields}}}
```

A fee with no table covering the date, or no matching row, comes back as `null` with a reason in the matching `*_unavailable` field; it is never estimated. Values from a draft table carry `data_class: "assumption"` and a `table_unconfirmed` warning; values from a confirmed table carry `observed`.
