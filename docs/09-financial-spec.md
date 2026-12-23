# Financial Calculation Specification

Engine: pure Python using `decimal.Decimal`. Intermediate precision at least 28 digits; no rounding until output. Output rounds half-up: money 2 decimals (unit costs also exposed at 4), rates 4. Every result records `engine_version`, fee table version and tariff set version.

## Symbols (per unit unless stated)

P selling price; Q order quantity; M manufacturing; K packaging and customisation; T prep per unit; V dutiable value; N units sold in a period.

## Landed cost

- `V = M + K_dutiable + assists_per_unit`. US customs value is generally transaction value excluding international freight and insurance; the user confirms the basis.
- `Duty = V × Σ ad_valorem_rates + specific_duty_per_unit`
- Components of duty are listed separately: base (MFN), Section 301 programmes, Section 232, antidumping or countervailing, other. Stacking and exemptions are data, not code.
- `MPF = clamp(entry_value × mpf_rate, mpf_min, mpf_max)`; `HMF = entry_value × hmf_rate` (ocean only). Rates come from the versioned tariff set.
- `L = M + K + T + Duty + (freight + insurance + brokerage + inspection + drayage + MPF + HMF + other_shipment) / Q`
- Tooling, samples, photography, design and certification are launch fixed costs `F_launch`, not part of L (the user may choose to amortise for display).

## Amazon costs

- Referral: `Ref = max(tiered_rate(P, category), minimum_fee)`
- FBA fulfilment: lookup by size tier, shipping weight (max of unit and dimensional weight where the table requires), and price band; plus any surcharge in force.
- Storage: `cubic_feet × monthly_rate(season) × average_months_stored`, plus aged-inventory surcharges when months exceed thresholds.
- Inbound placement, inbound transport, low-inventory and defect fees: explicit inputs.
- FBM: replace FBA fulfilment and storage with pick/pack, outbound shipping and own storage.

Fee tables are entered from official Amazon pages by a platform admin with source URL and effective dates. Until a table is verified, fees are user inputs and flagged `assumption`.

## Advertising

- `ACoS = ad_spend / ad_attributed_revenue`
- `TACoS = ad_spend / total_revenue`
- `Ad = P × TACoS`. If the user gives ACoS and ad share of sales `a`: `TACoS = ACoS × a`.

## Returns

With return rate r, resellable share s, processing fee h:

- `referral_refund = Ref − min(admin_cap, admin_share × Ref)` (inputs 5.00 and 0.20, confirmed on Amazon's refund administration fee page on 2026-12-23)
- `ReturnLoss = r × (P − referral_refund + h − s × L)`

Fulfilment fees already paid are not refunded. A refund reverses the sale: the price goes back to the customer, part of the referral fee comes back, and a resellable unit returns to stock at its landed cost.

**Correction (2026-12-23).** The planning draft had `+ (1 − s) × L` in place of `− s × L`. That counted the landed cost of every returned unit twice (once in L, once in the write-off) and overstated return cost by `r × L` per unit, 0.48 in the example below. Only the corrected form reconciles with the cash-flow model, where `cash + inventory + receivables − payables` equals accumulated contribution at every period; a property test enforces this. Units are gross units shipped.

## Profit levels

| Level | Formula |
|---|---|
| Contribution before ads (CM1) | `P − Ref − Fulfil − Storage − Inbound − ReturnLoss − L − other_variable` |
| Contribution after ads (CM2) | `CM1 − Ad` |
| Operating profit (period) | `CM2 × N − fixed_operating − launch_amortisation` |
| Net profit (period) | `operating − interest − income_tax_estimate` (user rate; not tax advice) |

Ratios: margin after ads `CM2 / P`; break-even ACoS and TACoS `CM1 / P`; unit ROI `CM2 / L`; cash ROI `cumulative operating cash profit / peak cash required`; break-even units `ceil((F_launch + fixed_operating) / CM2)`, **undefined** when CM2 ≤ 0.

## Worked golden example

Illustrative inputs only; the duty rate and fees are not real quotes. Inputs are those in [06](06-api-contracts.md#calculate).

| Output | Value |
|---|---|
| Duty per unit (40% of 5.60) | 2.24 |
| L | 9.68058 |
| Referral | 4.4985 |
| Return loss | 1.0775455 |
| CM1 | 9.3133745 |
| Ad | 3.5988 |
| CM2 | 5.7145745 |
| Margin after ads | 0.1905 |
| Break-even TACoS | 0.3105 |
| Unit ROI | 0.5903 |
| Break-even units (F = 3000) | 525 |

This is the first test in `apps/api/tests/test_finance.py`. The values follow the corrected returns formula.

## Cash flow

Monthly (weekly optional) timeline: deposit at order, balance at shipment, freight at shipment, duty and fees at entry, inventory available after transit and check-in, sales with ramp curve, advertising, Amazon payout after a configurable delay and reserve, fixed costs, reorders when projected stock reaches the reorder point.

- Sales are gross units; the resellable share of returns re-enters stock in the next period.
- Initial capital: cash out before the first payout.
- Peak capital: absolute value of the lowest cumulative cash, taking each period's payments as leaving before its payouts arrive.
- Working capital: inventory at cost + receivables from Amazon − payables to suppliers.
- Capital recovery: first period where cumulative cash returns to zero or above; "not within horizon" otherwise.
- Budget gate: peak capital under the **conservative** scenario must not exceed available capital minus a contingency (default 15%).

## Inventory

- Safety stock `SS = z × sqrt(LT × σd² + d² × σLT²)` (daily demand d, lead time LT in days)
- Reorder point `ROP = d × LT + SS`
- Turnover `= COGS / average inventory at cost` (annualised); days of cover `= available units / d`

## Scenarios and sensitivity

| Driver | Conservative | Base | Optimistic |
|---|---|---|---|
| Price | −10% | 0 | +5% |
| Sales volume | −35% | 0 | +20% |
| Manufacturing | +8% | 0 | −3% |
| Freight | +30% | 0 | −10% |
| TACoS | +5 points | 0 | −2 points |
| Added duty | +10 points | 0 | 0 |
| Return rate | +3 points | 0 | −1 point |

All defaults are editable. Sensitivity varies one driver at a time (tornado) and two drivers on a grid, and reports the value of each driver at which CM2 reaches zero.

## Risk simulation

Three scenarios show three points. The simulation draws every driver at once from a triangular distribution between its conservative and optimistic value, with the base case as the most likely point, and reports the spread of contribution, margin and period profit, the probability of a loss, the probability of missing a target margin and, with a cash-flow model, the probability that peak capital exceeds the budget. It is seeded: the same seed gives the same result. The distribution shape is an assumption, not an estimate of real-world likelihood, and the output says so.

## Fee and tariff tables

Tables are JSON validated by `finance/fees.py`: `fba_fulfilment` (ordered size tiers with their weight basis, rates by tier, product type, price band and weight, per-increment fees, an optional surcharge share), `referral` (categories with tiers applied to the whole price or to portions, and a minimum), `storage` (rate per cubic foot by storage class and calendar month, aged surcharges) and `tariff_set` (MPF and HMF rates, duty programmes). A lookup that finds no row raises; the fee is then shown as missing, never guessed.

Draft tables transcribed from Amazon's pages on 2026-12-23 are in `apps/api/src/huntscout/modules/profitlab/templates/`, with sources in [research](research/2026-12-23-free-sources.md). A draft is usable but flagged as an assumption until a workspace admin confirms it against its source.

## Validation rules

Reject negative money, rates outside 0 to 1 (duty rates may reach 10, since antidumping duties exceed 100%), Q < 1, and numbers sent as JSON floats (money and rates are strings). Warn: price below total variable cost, tariff or fee table older than 30 days or past `effective_to`, missing dimensions, currency without FX date.
