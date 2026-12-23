# API Contracts

Base path `/api/v1`. JSON. OpenAPI generated from FastAPI is the source of truth once code exists; this document defines intent.

## Conventions

- Auth: bearer token from the managed auth provider. Organisation from `X-Org-Id`, verified against membership server-side.
- Money and rates are **strings** (`"29.99"`, `"0.15"`).
- Timestamps are RFC 3339 UTC.
- Cursor pagination: `?cursor=&limit=` → `{items, next_cursor}`.
- `Idempotency-Key` required on POSTs that spend money or start work.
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
| GET /lookups/interest?q= or ?article= ; GET /lookups/fx?base=&quote= | Three years of Wikipedia page views with a seasonal index; a daily reference exchange rate (built) | researcher |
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
| POST /missions ; GET /missions ; GET /missions/{id} | Missions | researcher |
| POST /missions/{id}/estimate | Expected cost and duration range | researcher |
| POST /missions/{id}/runs | Start | researcher |
| GET /runs/{id} ; GET /runs/{id}/steps | Status | viewer |
| GET /runs/{id}/events | SSE | viewer |
| POST /runs/{id}/cancel, /resume ; POST /steps/{id}/retry | Control | researcher |
| POST /runs/{id}/approvals/{approval_id} | Approve or reject a proposed constraint change | researcher |
| GET /runs/{id}/opportunities ; GET /opportunities/{id} | Ranked results | viewer |
| GET /opportunities/{id}/evidence | Citations | viewer |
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
| POST /runs/{id}/reports ; GET /reports/{id} ; GET /reports/{id}/export?format=pdf | Reports (no raw provider data dumps) | researcher |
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
POST /api/v1/missions
{"name":"Kitchen under 15k","depth":"standard","spend_cap_usd":"5.00",
 "constraints":{"capital_usd":"15000","risk_tolerance":"low",
  "categories_include":["Home & Kitchen"],"categories_exclude":["Grocery"],
  "price_min":"18","price_max":"60","target_margin_after_ads":"0.18",
  "max_lead_days":60,"sourcing":"any","fulfilment":"FBA"}}
```

## SSE events

`run.status`, `step.started`, `step.progress`, `step.completed`, `step.failed`, `strategy.revised`, `approval.required`, `budget.updated`, `opportunity.updated`. Each: `id` = per-run sequence number, `data` = `{run_id, seq, at, payload}`. Clients reconnect with `Last-Event-ID`.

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
