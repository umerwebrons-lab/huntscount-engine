# Data Providers: Capability, Licensing and Cost

Checked 2026-12-05. This is engineering research, not legal advice.

Evidence level: **A** = read on the provider's or authority's own page; **B** = secondary source or search excerpt; **C** = not verified.

Connector states: `planned`, `awaiting_credentials`, `verified_live`, `manual_import`, `disabled`. A connector reaches `verified_live` only after a contract test against the real service. **Nothing is `verified_live` today.**

## Free-source plan (2026-12-23)

The owner decided to use free resources only ([00](00-overview-assumptions-risks.md)). The verified facts are in [research/2026-12-23-free-sources.md](research/2026-12-23-free-sources.md). Where that note and the matrix below disagree, the note is newer.

| Provider | Gives us | State | Why |
|---|---|---|---|
| Amazon SP-API (own seller account) | Catalog search with sales ranks, fee estimates at a hypothetical price, competitor offers, gating check, own sales | planned, then `awaiting_credentials` | Free for a private app; needs the owner's Professional account and self-authorisation |
| CSV import | Any export the owner is entitled to use | `manual_import` | Always available |
| USITC tariff schedule | Base duty rate by HTS number, revision stamp | planned | Free, keyless. Additional duties (Section 301 and others) are **not** in the data |
| CPSC recalls, openFDA | Recall history for a product type | planned | Free, keyless |
| Wikimedia pageviews | Interest and seasonality proxy | planned | Free, CC0; needs a descriptive User-Agent |
| Frankfurter | Exchange rates for supplier quotes | planned | Free, keyless |
| Federal Register | Tariff notices | planned | Free, keyless |
| USPTO TSDR | Trademark status by serial number | planned | Free key; no text search exists |
| Keepa | History and discovery | `disabled` | Paid; optional later |
| Product Advertising API | | `disabled` | Retired by Amazon; successor not licensed for research |
| eBay Browse, Google Trends | | `disabled` | Partner-only with a licence that forbids price modelling; alpha by application only |

## Matrix

| Provider | Gives us | Access and auth | Cost | Storage and redistribution | Ev. | MVP state |
|---|---|---|---|---|---|---|
| Keepa API | Product data, price, rank, offer, Buy Box history, Product Finder, search, best sellers, sellers, deals | API key; token-metered; commercial use only | EUR 49 (20 tok/min), 459 (250), 2,499 (2,000), 11,099 (10,000) per month, net of VAT | Store, cache, display to customers, derive, train models: allowed. No resale, bulk download, data feed or third-party programmatic access without written consent. On termination delete stored data within 60 days | A | awaiting_credentials |
| Jungle Scout API | Product database, sales estimates, keywords by ASIN and keyword, historical search volume, share of voice | Key name and key; requires Growth Accelerator, Brand Owner or custom Cobalt account | USD 29 / 99 / 199 for 1k / 4k / 10k requests, overage 0.05; 300/min, 15/s (B) | The published agency and PE agreement bars making data available to third parties except pre-approved ones. Standard terms must be obtained | A (price), B (terms scope) | disabled until written permission; BYOK candidate |
| Amazon SP-API | Seller's own catalog, orders, inventory, fees; Brand Analytics reports | OAuth authorisation per seller; developer registration and roles. Brand Analytics requires the role plus Brand Registry | Planned developer fees were cancelled (announced May 2026) | Data Protection and Acceptable Use Policies apply; updated 2026-08-25 (WAF, encryption, testing, deletion duties). Cross-seller aggregation rules must be reviewed before any calibration use | A (roles, policy update), B (fee cancellation) | disabled until developer approval |
| Product Opportunity Explorer | Niche demand data in Seller Central | No public API found in this research | n/a | Seller's own use | C | manual_import |
| Licensed SERP / product APIs (Rainforest, DataForSEO and similar) | Live search results, listings, some reviews | API key | Rainforest from about USD 23 to 66/month entry; DataForSEO about USD 1.50 to 5 per 1,000 | These collect from Amazon pages. Legal review of terms and risk required before use | B | disabled |
| Amazon reviews | Review text | Sign-in reportedly required beyond a handful of reviews | n/a | No login-based or restriction-bypassing collection | B | manual_import |
| Google Trends API | Search interest | Official **alpha**, application only | Not published | Per alpha terms | A | manual_import; apply for alpha |
| eBay Browse API | Active listings and prices | OAuth app; production access approval | Free tier with limits (C) | eBay API license | B | planned P2 |
| Walmart | Marketplace APIs tied to a seller account | Seller credentials | n/a | Seller use | B | disabled |
| Etsy Open API v3 | Listings | Commercial access requires review | n/a | Etsy API terms | B | disabled |
| Reddit Data API | Discussions | Approval before access; written approval for commercial use | To be agreed | Restricted, including model training | B | disabled |
| TikTok Research API | n/a | Non-commercial researchers only | n/a | Not usable by us | A | disabled |
| Pinterest API | Pins, some trend data | App review | C | Pinterest terms | B | disabled |
| Alibaba | Supplier data | An open platform exists; buyer-side supplier search access not verified | C | C | C | manual_import |
| Thomasnet and US directories | Domestic suppliers | No public API verified | C | C | C | manual_import |
| Import records (ImportYeti, ImportGenius, others) | Shipment history | Commercial licences | C | C | C | disabled |
| USPTO Open Data Portal | Trademark status (TSDR), patent data (PatentsView migrated here in March 2026) | API key | Free | Government data; rate limits | A/B | planned P1 |
| CPSC recalls and SaferProducts | Recalls, incident reports | Public web services | Free | Government data | C | planned P1, verify endpoints |
| USITC HTS | Tariff schedule and China Section 301 lists | Public, `hts.usitc.gov` | Free | Government data. Reference lists are not authoritative on their own | A | planned P1 |
| Freight quotes (Freightos and others) | Rates | Commercial API access not verified | C | C | C | manual_import |

## Primary sources

- Keepa pricing: https://keepa.com/api/pricing ; terms: https://keepa.com/terms ; docs: https://keepa.com/api-docs/
- Jungle Scout API: https://www.junglescout.com/products/jungle-scout-api/ ; docs: https://developer.junglescout.com/ ; agreement: https://www.junglescout.com/msa-for-agencies-private-equity/
- SP-API roles: https://developer-docs.amazon.com/sp-api/docs/roles-in-the-selling-partner-api ; Brand Analytics reports: https://developer-docs.amazon.com/sp-api/docs/report-type-values-analytics ; policy update: https://developer.amazonservices.com/policy-update-for-sp-api ; fee cancellation (secondary): https://novadata.io/resources/news/amazon-sp-api-subscription-fees-2026
- Amazon agent policy announcement (effective 2026-03-04): https://sellercentral.amazon.com/seller-forums/discussions/t/84e3f6b1-42f7-4cf3-a189-a5cc8d78d838
- Google Trends API alpha: https://developers.google.com/search/apis/trends
- TikTok research tools: https://developers.tiktok.com/products/research-api/
- Reddit data access: https://support.reddithelp.com/hc/en-us/articles/14945211791892
- USPTO: https://developer.uspto.gov/api-catalog/tsdr-data-api ; https://data.uspto.gov/support/transition-guide/patentsview
- HTS: https://hts.usitc.gov/

## Verification checklist before building any connector

Official docs URL and version; auth; endpoints used; quota and cost per call; allowed storage duration; display and redistribution rights; training rights; deletion duties; commercial eligibility; test with a real key; record the result in `provider_registry` and this file.

## Open items for Keepa (milestone 2 spike)

Token cost of each request type used; availability and meaning of monthly-sold, referral-fee and FBA-fee fields; Product Finder filter limits; behaviour when tokens run out; history coverage for new ASINs.

## Adapter contract

```python
class ProductDataProvider(Protocol):
    key: str
    def capabilities(self) -> set[Capability]: ...
    async def health(self, cred: Credential) -> Health: ...
    def estimate_cost(self, req: ProviderRequest) -> CostEstimate: ...
    async def search(self, q: ProductQuery, ctx: CallContext) -> Page[ProductSummary]: ...
    async def products(self, asins: list[Asin], ctx: CallContext) -> list[Product]: ...
    async def history(self, asin: Asin, series: set[Series], ctx: CallContext) -> History: ...
```

Every returned record carries `Provenance(provider, endpoint, retrieved_at, data_class, license_policy_id, raw_ref)`. Unsupported capabilities raise `CapabilityUnavailable`; they never return empty data that looks like a real result.

Shared middleware: token-bucket rate limit per credential; cache with TTL from the licence policy; retries with exponential backoff and jitter on transient errors only; circuit breaker per provider; usage ledger entry per call; typed errors (`auth`, `quota`, `rate_limited`, `unavailable`, `bad_request`, `license_blocked`).

## Sales estimation without a proprietary model

| Layer | Source | Class | Use |
|---|---|---|---|
| 1 | Amazon "bought in past month" figure if exposed by the provider | observed (bucketed lower bound) | Floor |
| 2 | Sales-rank drop frequency and category-relative rank | platform_estimate | Range |
| 3 | Jungle Scout estimate (only if licensed) | provider_estimate | Corroboration |
| 4 | Calibrated model from authorised actual sales | platform_estimate | Later |

Output is always `{low, base, high, method, confidence}`. If only layer 2 is available for a slow or volatile ASIN, confidence is low and the UI says so.
