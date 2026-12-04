# Estimated Operating Costs

Planning estimates, not quotes. Keepa and Anthropic unit prices were checked or taken from a current model table; hosting, auth and tooling figures are **unverified assumptions**.

## Model cost per standard mission (assumed token volumes, no caching or batch discount)

| Work | Model | Input / output tokens | USD |
|---|---|---|---|
| Director, about 6 calls | claude-opus-5-5 | 90k / 12k | 0.60 |
| Analysts, about 12 calls | claude-sonnet-5-5 | 240k / 30k | 0.78 |
| Extraction, about 40 calls | claude-haiku-5-5 | 240k / 32k | 0.04 |
| Validation, 2 calls | claude-opus-5-5 | 60k / 6k | 0.36 |
| **Total** | | | **about 1.80** |

Thinking tokens bill as output, so budget about 1.5× until measured. Suggested default caps: quick USD 1, standard USD 4, deep USD 10. Re-baseline after the first 20 live missions; caching and batch processing should lower the figure.

## Data throughput per standard mission (assumed, verify in B202)

About 600 to 900 Keepa tokens (screen about 300 products, deepen about 30). At 20 tokens per minute that is 30 to 45 minutes when the bucket is empty; unused tokens accumulate for up to 60 minutes, which allows a burst. At 250 per minute it is a few minutes.

| Keepa plan | EUR / month | Tokens / month | Theoretical missions at 750 tokens |
|---|---|---|---|
| 20/min | 49 | 892,800 | about 1,190 |
| 250/min | 459 | 11,160,000 | about 14,880 |

Real capacity is far lower because demand is not spread evenly around the clock. With BYOK, this cost sits with the customer.

## Development budget (owner decision, 2026-12-05)

Keepa entry plan plus at most USD 100 per month for models. At USD 1.80 to 2.70 per standard mission that is about 35 to 55 live missions, shared with evaluation runs. Therefore: tests and CI use recorded or stubbed model responses; development defaults to quick depth; the gateway enforces the monthly cap and warns at 70%.

## Monthly estimate (USD, excluding VAT)

| Item | Development | Private beta (~25 workspaces) | Early growth (~300 workspaces) |
|---|---|---|---|
| Keepa (platform key) | ~55 | ~55 (customers bring their own keys) | ~500–2,700 |
| Models | up to 100 | 300–900 (about 200 missions at 1.8–4.5) | 5,000–13,000 (about 3,000 missions) |
| Hosting, database, Redis, storage | 0–30 | 120–300 | 700–1,800 |
| Auth, email, monitoring | 0–25 | 50–200 | 300–900 |
| Domain, CI, misc | 10 | 30 | 150 |
| **Indicative total** | **~170–220** | **~550–1,500** | **~6,700–18,500** |

Excluded: salaries, legal review, penetration testing, billing fees, optional Jungle Scout, SERP or review providers.

## Pricing implication

At USD 2–5 variable model cost per standard mission, unlimited missions on a low monthly plan is not viable. Plans should include a mission allowance with metered overage, and show estimated cost before each run.
