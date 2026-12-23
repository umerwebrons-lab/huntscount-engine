# Database Design

```mermaid
erDiagram
  ORGANIZATION ||--o{ MEMBERSHIP : has
  USER ||--o{ MEMBERSHIP : holds
  ORGANIZATION ||--o{ PROVIDER_CREDENTIAL : owns
  ORGANIZATION ||--o{ RESEARCH_MISSION : runs
  ORGANIZATION ||--o{ WATCHLIST : keeps
  ORGANIZATION ||--o{ SUPPLIER : records
  ORGANIZATION ||--o| SUBSCRIPTION : has
  PRODUCT ||--o{ PRODUCT_SNAPSHOT : has
  PRODUCT ||--o{ TIMESERIES_POINT : has
  WATCHLIST ||--o{ WATCHLIST_ITEM : contains
  PRODUCT ||--o{ WATCHLIST_ITEM : referenced
  RESEARCH_MISSION ||--o{ RESEARCH_RUN : attempts
  RESEARCH_RUN ||--o{ RUN_STEP : consists
  RESEARCH_RUN ||--o{ RUN_EVENT : emits
  RESEARCH_RUN ||--o{ STRATEGY_REVISION : records
  RUN_STEP ||--o{ EVIDENCE : collects
  RUN_STEP ||--o{ MODEL_CALL : makes
  RESEARCH_RUN ||--o{ OPPORTUNITY : proposes
  OPPORTUNITY ||--o{ OPPORTUNITY_PRODUCT : covers
  OPPORTUNITY ||--o{ FINDING : supported_by
  FINDING ||--o{ FINDING_EVIDENCE : cites
  EVIDENCE ||--o{ FINDING_EVIDENCE : cited
  OPPORTUNITY ||--o{ SCORE_RESULT : scored
  SCORING_PROFILE ||--o{ SCORE_RESULT : version
  OPPORTUNITY ||--o{ FINANCIAL_SCENARIO : modelled
  SUPPLIER ||--o{ QUOTE : gives
  QUOTE ||--o{ QUOTE_TIER : has
  OPPORTUNITY ||--o{ COMPLIANCE_ITEM : screened
  RESEARCH_RUN ||--o{ REPORT : produces
  ORGANIZATION ||--o{ USAGE_LEDGER : accrues
  ORGANIZATION ||--o{ AUDIT_LOG : logs
```

## Key tables

All tables: `id uuid` (v7), `created_at timestamptz`, `updated_at` where mutable. Tenant tables also have `org_id uuid not null`.

| Table | Important columns |
|---|---|
| organization | name, status, data_region |
| user | auth_subject (unique), email |
| membership | org_id, user_id, role: owner, admin, researcher, viewer |
| provider_registry | Not a table: the list of sources is code (`modules/providers/registry.py`). State is derived per workspace from `provider_connections` |
| provider_connections (built; replaces provider_credential) | org_id, provider_key (unique together), credential bytea (encrypted with the server key), credential_set_by, credential_set_at, last_check_at, last_check_ok, last_check_detail |
| provider_calls (built) | org_id, provider_key, operation, ok, status_code, duration_ms, created_at. One row per real network call; the application role can only insert and read |
| provider_cache (built) | org_id, provider_key, cache_key (primary key together), payload jsonb, fetched_at, expires_at. Never shared between workspaces |
| license_policy | cache_ttl, retention, display_allowed, export_allowed, delete_on_termination_days |
| products (built) | org_id, marketplace, asin (unique together per workspace), title, brand, category, note, weight_lb, length_in, width_in, height_in; the latest price, rating, review_count, bsr, monthly_sales, monthly_revenue, seller_count; `current jsonb` (for each figure the date and source it came from); observed_on. Current figures are recomputed from the readings, never edited directly |
| product_imports (built) | org_id, filename, source_label, observed_on, mapping jsonb, row_count, created_count, updated_count, skipped_count, problems jsonb, created_by. The application role can only insert and read |
| product_snapshots (built; replaces product_snapshot and timeseries_point) | org_id, product_id, source: csv_import, manual, amazon_sp_api; source_label, import_id, observed_on, and the seven figures as typed, checked columns. One row per product, date, source and label; the same key again replaces the figures. Foreign keys include org_id |
| watchlists, watchlist_items (built) | org_id, name (unique per workspace); watchlist_id, product_id, added_by. Foreign keys include org_id |
| research_missions (built) | org_id, name, depth: quick, standard, deep; constraints jsonb, constraints_version, limits jsonb (the limits the user changed), spend_cap_usd, idempotency_key (unique per workspace when given), created_by |
| research_runs (built) | org_id, mission_id, attempt (unique per mission), resumed_from, status (one of twelve, checked), status_reason, constraints jsonb (the run's own copy, changed only by an approved question), budget jsonb, spent jsonb, result jsonb, version, event_seq, retry_at, started_by, started_at, finished_at. A partial unique index allows one unfinished run per mission |
| run_steps (built) | org_id, run_id, position, stage, kind, title, critical, status: pending, running, succeeded, failed_final, skipped, cancelled; input jsonb, input_hash, idempotency_key (unique per workspace), output jsonb, error jsonb, attempts, reused_from, available_at, started_at, finished_at |
| run_events (built) | org_id, run_id, seq (primary key together with run_id), type, payload jsonb, at. The application role can only insert and read |
| run_approvals (built) | org_id, run_id, kind, title, reason, proposal jsonb, evidence jsonb, status: pending, approved, rejected, expired; note, expires_at, decided_by, decided_at |
| strategy_revisions (built) | org_id, run_id, approval_id, before jsonb, after jsonb, reason, approved_by. The application role can only insert and read |
| run_queue (built) | run_id (primary key, removed with its run), org_id, available_at, lease_owner, lease_until. **The one table with a workspace column and no row-level security:** a worker must find the next run before it knows the workspace. It holds identifiers and times only, and a test pins its columns |
| opportunities (built; replaces finding, score_result and opportunity_product) | org_id, run_id, asin (unique per run), title, brand, category as the run found them; status: ranked, insufficient_evidence, excluded, blocked; rank (set only when ranked), score, score_low, score_high, known_weight, confidence, band, rank_value, profile (the scoring profile's version), verdict: holds, weak; `detail jsonb` (the parts of the score with the figures behind each, gates, the cost limit, findings, the case against, the plan). Removed with its run |
| evidence (built) | org_id, run_id, opportunity_id, position, key (the name findings cite it by, unique per opportunity), label, value, kind: reading, table, plan, calculation, rule, lookup; data_class, source, observed_on, method, inputs jsonb. The application role can insert, read and delete, never update |
| scoring_profile | Not a table: a profile is code (`modules/scoring/profile.py`), so it cannot be edited after results were scored with it. A change is a new version; each result stores the version it was scored with |
| financial_scenarios (built) | org_id, name, inputs jsonb (the whole Profit Lab screen), outputs jsonb, engine_version, fee_table_version, tariff_set_version, created_by |
| reference_tables (built; replaces fee_table / tariff_rate) | org_id, kind: fba_fulfilment, referral, storage, tariff_set; marketplace, name, version (unique per org, kind and marketplace), effective_from, effective_to, source_url, note, status: draft, verified, retired; data jsonb, created_by, verified_by, verified_at |
| supplier / quote / quote_tier | currency, fx_rate, fx_date, incoterm, moq, unit_price, lead_days, tooling, sample_cost, valid_until |
| compliance_item | area, status: open, needs_professional, user_accepted_risk, blocked; never "cleared" by AI |
| usage_ledger | kind: provider_tokens, model_tokens, storage; quantity, unit_cost, cost_usd, run_id, idempotency_key |
| audit_log | actor, action, target, metadata; append-only |
| webhook_event | provider, event_id (unique), processed_at |

## Rules

- **Isolation:** row-level security on every tenant table, policy `org_id = current_setting('app.org_id')::uuid`. The application role cannot bypass it. A test fails the build if a table with `org_id` lacks it; the only listed exception is `run_queue` (above). Child tables carry `org_id` too, with composite foreign keys preventing cross-tenant references.
- **Shared product cache:** data fetched with a platform credential may be shared (`scope_org_id is null`) if the licence policy allows. Data fetched with a customer's own key stays scoped to that organisation.
- **Money:** `numeric(18,6)`; currency column beside it. No floating point.
- **Mock data:** lives only in separate development databases; `data_class='mock'` is rejected by a check constraint in production.
- **Retention:** per licence policy; a deletion job removes a provider's data when its contract ends (Keepa: within 60 days).
- **Migrations:** Alembic, forward-only in production, expand then contract for breaking changes. CI applies from empty and from the previous release.
