# Opportunity Scoring Specification

Pure, deterministic and versioned. A published profile is immutable; changes create a new version and old results keep theirs.

## Order of evaluation

1. Hard gates
2. Dimension scores (0 to 100)
3. Weighted total with range
4. Evidence confidence (separate)
5. Ranking

## Hard gates

| Gate | Result |
|---|---|
| Prohibited or user-excluded category | excluded |
| Conservative-scenario peak capital over budget | excluded |
| Conservative CM2 ≤ 0 | excluded |
| Material compliance or IP issue unresolved | **blocked**: shown separately, not ranked, whatever the other scores |
| Minimum order cost over budget | excluded |
| Hazardous or regulated category the user has not opted into | blocked |

AI can raise a gate flag. Only a user action with a written reason can record accepted risk, and some categories cannot be overridden.

## Dimensions (proposed default weights)

| Dimension | Weight | Inputs (initial) |
|---|---|---|
| Demand | 0.20 | Niche monthly units (base), trend slope, keyword demand if available |
| Profitability | 0.20 | Margin after ads, unit ROI, CM2 in USD |
| Competition opportunity | 0.15 | Median review count of top sellers, brand and seller concentration, Amazon as seller, new-entrant success |
| Differentiation | 0.15 | Complaint frequency and fixability, rating gap, feature whitespace |
| Sourcing feasibility | 0.10 | Quotes available, MOQ fit, lead time, supplier count |
| Stability | 0.08 | Price and rank volatility, seasonality concentration, history length |
| Compliance and IP risk | 0.07 | Certification burden, recall history, trademark and patent flags (higher score = lower risk) |
| Capital efficiency | 0.05 | Peak capital against budget, recovery time, turnover |

Each metric maps to 0–100 with a piecewise-linear curve stored in the profile. Initial curves are judgement-based and labelled **uncalibrated**. Example: margin after ads `0.05→0, 0.15→50, 0.25→80, 0.35→100`.

## Missing data

A dimension without enough inputs is `unknown`. It is not guessed and weights are not silently redistributed.

- `score_low` counts unknowns as 0; `score_high` counts them as 100.
- Headline score counts unknowns as 35 (a deliberate penalty) and shows the range.
- If known weight is below 0.65, or Profitability or Demand is unknown, status is `insufficient_evidence` and the item is not ranked.

## Evidence confidence (0 to 1)

Per metric: `class_weight × freshness × corroboration × completeness`.

| Class | Weight |
|---|---|
| observed | 1.00 |
| user_supplied quote with document | 0.85 |
| provider_estimate | 0.65 |
| platform_estimate | 0.50 |
| assumption | 0.30 |
| ai_inference | 0.25 |

Freshness decays by half every `half_life` days (price and rank 14, quotes 45, tariffs 30). Corroboration: 1.0 with two independent sources, 0.85 with one. Overall confidence is the weight-averaged metric confidence. Bands: High ≥ 0.70, Medium 0.45–0.69, Low < 0.45. `mock` data cannot be scored in production.

## Ranking

Sort ranked items by `score × (0.7 + 0.3 × confidence)`; always display score and confidence separately.

## Explainability

Each result stores metric values, curve outputs, weights, gates, evidence IDs and the profile version. The UI shows a contribution breakdown and "what would change this score".

## Calibration (later)

With authorised sales outcomes: track rank correlation and precision of the top 10, estimate error for sales and margin, back-test on historical snapshots without look-ahead, and release new weights only as new versions after review. Check licence and SP-API policy before using any seller data across tenants.
