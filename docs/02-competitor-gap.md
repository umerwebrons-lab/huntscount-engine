# Competitor Feature Gap

Caveat: the competitor columns reflect general product knowledge and were **not** re-verified on 2026-12-05. Confirm against current vendor pages before using in marketing. Keepa and Jungle Scout API facts that were verified are in [03](03-data-providers.md).

Legend: Y offered, P partial, N not a focus.

| Capability | Helium 10 | Jungle Scout | Keepa | Our MVP | Our target |
|---|---|---|---|---|---|
| Product database filtering | Y | Y | Y (Product Finder) | P (via Keepa) | Y |
| In-page SERP analysis | Y (extension) | Y (extension) | P (extension charts) | N | P3 |
| Long price and rank history | P | P | Y | Y (via Keepa) | Y |
| Sales estimates | Y | Y | P | P, ranged | Calibrated |
| Reverse ASIN, search volume | Y | Y | N | P (import) | Depends on licence |
| Review analysis | Y | Y | N | P (import) | Y with licensed source |
| Supplier search | P | Y (supplier database) | N | Manual quotes | Directory integrations if licensed |
| Profit calculator | Y | Y | N | Y, with scenarios, duties, cash flow | Y |
| Autonomous research missions | P (AI assistants) | P (AI assistants) | P (assistant connector) | Y | Y |
| Per-claim provenance and confidence | N | N | n/a | Y | Y |
| Capital-constrained ranking | P | P | N | Y | Y |

Vendors are adding AI assistants quickly: Jungle Scout markets "Agents" and Keepa ships a hosted connector for Claude and ChatGPT. A chat layer over Amazon data is therefore not a differentiator.

## Where we can differentiate

1. Auditable missions: strategy decisions, criteria changes, evidence and cost are all inspectable.
2. Capital-aware recommendations: landed cost, duties and cash timing decide ranking, not demand alone.
3. Honest uncertainty: ranges and a separate confidence score; hard compliance gates.
4. Supplier quote comparison feeding directly into the same financial engine.
5. Independent validation that tries to disprove each recommendation.

## Where we will be weaker at launch

Data breadth (no proprietary keyword index or browser extension), estimate accuracy (no large calibration set), review volume, and brand trust. The product should not claim parity with these tools.
