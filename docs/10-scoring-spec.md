# Opportunity Scoring Specification

Pure, deterministic and versioned. A published profile is immutable; changes create a new version and old results keep theirs.

**Built in milestone 4** as profile `v1-uncalibrated` (`apps/api/src/huntscout/modules/scoring/`). The sections below are the design; where the built profile differs, [As built](#as-built-v1-uncalibrated) at the end says how and why.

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

## As built: v1-uncalibrated

| Design above | Built | Why |
|---|---|---|
| Six hard gates | Two: no landed cost leaves the margin wanted (`excluded`); the product matches a regulated kind the mission has not allowed (`blocked`) | Capital is a limit on the cost of a first order, not a gate: there is no quote or order quantity to test. There is no IP check to raise a flag |
| A user action with a written reason records accepted risk; some categories cannot be overridden | The mission allows a regulated kind for all its products (`allow_regulated`). No per-result acceptance, no written reason, no kind that cannot be allowed | The opt-in the gate table asks for is built; accepting risk on one result waits until there is somewhere to keep the reason |
| Profitability from margin after ads, unit ROI, CM2 | The highest landed cost as a share of the price (0.6) and the profit a unit at that cost (0.4) | Margin and ROI need a product cost nobody has. See [milestone 4](milestones/m4.md) |
| Demand from niche units, trend, keywords | Units a month on the listing (0.7), change over 90 days (0.3) | Listings are not grouped into niches; no keyword data |
| Competition from top sellers' median reviews, concentration, Amazon as seller, new entrants | Reviews on the listing (0.45), revenue a month for each review (0.35), the largest brand's share of the catalog's category (0.20) | The catalog is what the owner loaded, not a ranked list of sellers |
| Differentiation from complaints, rating gap, whitespace | Star rating alone | No review text is read |
| Sourcing from quotes, MOQ, lead time, suppliers | Best quote against the highest landed cost. Unknown for every result until quotes exist | Milestone 5 |
| Stability from volatility, seasonality, history length | How much the price moves (0.5) and the sales rank moves (0.5), from at least three readings over 30 days | Seasonality needs a year of readings. A mission reads the seasonal pattern of public interest instead ([milestone 4](milestones/m4.md#public-interest-in-a-mission)), as evidence and a doubt and not as a score: page views are not sales |
| Compliance from certification burden, recalls, IP flags | The number of rules the product's name and category match (0.7): none 85, one 60, two 40, four 10, six 0. Our estimate, one source, does not age. Unknown when the product points at something the rule set has no rule for. Recalls in five years (0.3): none 100, two 75, five 50, fifteen 15, thirty 0, counted from the commission's published recalls for words worked out from the product's name, when the mission looked them up ([milestone 4](milestones/m4.md#recalls-in-a-mission)) | The rules are eleven, written from regulators' pages ([milestone 4](milestones/m4.md#product-rules)). A count that leaves out unread rules would be short, so none is given |
| Capital from peak capital, recovery time, turnover | A first order as a share of the capital | The cash timeline needs a product cost |
| Freshness half-lives: price and rank 14, quotes 45, tariffs 30 | 14 days for the cost limit, profit, volatility and capital; 45 for quotes; 30 otherwise; rules do not age | |
| Rank by `score × (0.7 + 0.3 × confidence)` | `score × (1 − s + s × confidence)`, with `s` 0.5, 0.3 or 0.15 for a risk tolerance of low, medium or high | The mission's risk tolerance needed an effect. Medium is the design's formula |
| `user_supplied` 0.85 only for a quote with a document | 0.85 for any figure the owner entered or imported as their own | No documents are stored yet |

Unchanged from the design: the weights of the eight dimensions; unknown dimensions counting 35, 0 and 100; `insufficient_evidence` below 0.65 of known weight or without demand or profitability; the class weights; one source 0.85, two 1.00; the bands; confidence as class × freshness × corroboration × completeness.

A dimension is unknown when a metric it needs is missing. Its other metrics are then not scored either. Within a known dimension, the points come from the metrics that are known, each weighted by its share among them: a missing optional metric never lowers the points. Class, freshness and corroboration are worked out for each metric; completeness is the share of the dimension's metric weight that was measured, and it multiplies the dimension's confidence.

Tests: 33 for the engine. Properties: scores, ranges and confidence stay in bounds; the same inputs always give the same result; a gate always wins; learning more never widens the range. The rest are worked cases.

## Calibration (later)

With authorised sales outcomes: track rank correlation and precision of the top 10, estimate error for sales and margin, back-test on historical snapshots without look-ahead, and release new weights only as new versions after review. Check licence and SP-API policy before using any seller data across tenants.
