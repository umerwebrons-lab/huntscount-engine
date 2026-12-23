# Free data sources: verification notes (2026-12-23)

Engineering research, not legal advice. Evidence: **A** = read on the provider's own page or seen in a real response; **B** = secondary source; **C** = not verified. This note backs the decision recorded in [00](../00-overview-assumptions-risks.md) to build on free sources only, and feeds [03](../03-data-providers.md).

## Amazon Selling Partner API (own seller account)

`D/` = `https://developer-docs.amazon/sp-api/`.

- **Cost:** Amazon cancelled the planned developer fees ("will not move forward with the SP-API usage and annual fees at this time"), https://developer.amazonservices.com/cancellation-of-sp-api-fees (A, undated; secondary sources date it May 2026). Sellers integrating their own account were never in scope (B).
- **Prerequisite:** a Professional selling account; the primary account user registers. `D/docs/registering-as-a-developer` (A).
- **Registration:** Seller Central > Apps and Services > Develop Apps > "Private Developer", pick roles, accept the agreement, Acceptable Use Policy and Data Protection Policy. `D/docs/register-as-a-private-developer` (A).
- **Credentials:** an app client gives an LWA client ID and secret; "Authorize app" (self-authorisation, works in draft status) gives a refresh token. `D/docs/self-authorization` (A).
- **Token:** `POST https://api.amazon.com/auth/o2/token` with `grant_type=refresh_token`, `refresh_token`, `client_id`, `client_secret`; the access token lasts about an hour. Calls send `x-amz-access-token`, `x-amz-date` and a `user-agent`. `D/docs/connecting-to-the-selling-partner-api` (A).
- **No AWS signing** since 2 Oct 2023 (A, changelog). North America host: `https://sellingpartnerapi-na.amazon.com` (A).

| Operation | Method and path | Role | Rate / burst per second | Use |
|---|---|---|---|---|
| searchCatalogItems | GET `/catalog/2022-04-01/items` | Product Listing | 2 / 2 | Keyword or identifier search, page size 20, at most 1,000 results; `includedData` = attributes, classifications, dimensions, identifiers, images, productTypes, relationships, salesRanks, summaries |
| getCatalogItem | GET `/catalog/2022-04-01/items/{asin}` | Product Listing | 2 / 2 | Same datasets for one ASIN |
| getMyFeesEstimateForASIN | POST `/products/fees/v0/items/{Asin}/feesEstimate` | Pricing or Product Listing | 1 / 2 | Fees at a hypothetical price (`PriceToEstimateFees`, `IsAmazonFulfilled`) |
| getMyFeesEstimates | POST `/products/fees/v0/feesEstimate` | Pricing or Product Listing | 0.5 / 1 | Batch, up to 20 |
| getItemOffers | GET `/products/pricing/v0/items/{Asin}/offers` | Pricing or Product Listing | 0.5 / 1 | Offer counts, Buy Box price and seller, up to 20 offers |
| getCompetitivePricing | GET `/products/pricing/v0/competitivePrice` | Pricing or Product Listing | 0.5 / 1 | 20 ASINs: Buy Box price, offer listings, ranks |
| getCompetitiveSummary | POST `/batches/products/pricing/2022-05-01/items/competitiveSummary` | Pricing | 0.033 / 1 | 20 ASINs: featured and lowest offers |
| getListingsRestrictions | GET `/listings/2021-08-01/restrictions` | Product Listing | 5 / 10 | Gating for this account: `APPROVAL_REQUIRED`, `NOT_ELIGIBLE`, `ASIN_NOT_FOUND` |
| getItemEligibilityPreview | GET `/fba/inbound/v1/eligibility/itemPreview` | Amazon Fulfillment | 1 / 1 | FBA inbound eligibility and reason codes |

All rows A (reference pages and Amazon's models repository). Rates are defaults; the live value is in the `x-amzn-RateLimit-Limit` header.

- **Own sales:** report `GET_SALES_AND_TRAFFIC_REPORT` needs the Brand Analytics role but not Brand Registry (A). Search-term and search-query reports need Brand Registry (A).
- **Not available:** no "bought in past month" or sales estimate field was found in the Catalog Items model or any SP-API document.
- **Field names used by the adapter** (A, read 2026-12-23 from Amazon's models repository, `catalogItems_2022-04-01.json` and `productPricingV0.json`): catalog `summaries[].itemName`, `brand`, `websiteDisplayGroupName`, `browseClassification.displayName`; `salesRanks[].displayGroupRanks[].title` and `rank`; `dimensions[].package` and `item`, each with `height`, `length`, `width`, `weight` as `{unit, value}` (the model lists no allowed units; its samples show inches, pounds, centimeters, kilograms); search `numberOfResults`, `pagination.nextToken`, `items`, `pageSize` at most 20; offers `payload.Summary.TotalOfferCount`, `BuyBoxPrices[]` and `LowestPrices[]` with `condition`, `LandedPrice`, `ListingPrice`, `Shipping` as `{CurrencyCode, Amount}`; errors under `errors[]` with `code` and `message`. Token answer: `access_token`, `token_type`, `expires_in`. Request headers: `x-amz-access-token`, `x-amz-date`, and a `user-agent` of the form `App/Version (Language=...)`.
- **Not verified:** any of the above against a live answer; whether a fee estimate succeeds for an ASIN the seller does not list; the `FeeType` names in the response; Amazon retail's own seller ID; which roles each call needs beyond the reference pages.

### Policy points that constrain the design

Acceptable Use Policy, https://sellercentral.amazon.com/mws/static/policy?documentType=AUP&locale=en_US (A):

- 3.5: keys that make no successful call in 90 days are deleted.
- 3.8: request only information the application needs.
- 4.3: no external data services that vend data retrieved from Amazon's websites. This rules out third-party scraper APIs.
- 4.4: no aggregating data across authorised users' businesses to provide or sell to others.
- 4.5: "Do not use insights about Amazon's business for your own business purposes." **Open question for the owner:** read this clause before relying on API data for product selection.
- 4.6: no disclosure to outside parties.

Data Protection Policy, https://sellercentral.amazon.com/mws/static/policy?documentType=DPP&locale=en_US (A):

- 1.7: keep information only as long as strictly necessary; delete within 30 days of a notice or loss of authorisation.
- 1.8: store it separately or tag the origin of all data. Every stored record carries its provider.
- 1.5: TLS 1.2 or higher. Keep personal data out of the store entirely.

## Other Amazon access

- **Product Advertising API 5.0 is retired**; calls return 403 (A, https://affiliate-program.amazon.com/creatorsapi/docs/en-us/paapiv5-deprecation). The replacement Creators API needs 10 qualifying affiliate sales in 30 days and its licence allows content only "to send end users and sales to an Amazon Site", with no "aggregating, analyzing, extracting, or repurposing" (A). Not usable for research.
- **Automated access to amazon.com is not permitted.** The Conditions of Use exclude "any use of data mining, robots, or similar data gathering and extraction tools", and agents must identify themselves and not circumvent controls (A, https://digprjsurvey.amazon.com/csad/help/node/GLSBYFE9MGKKQXXM).

## Free public APIs

| Source | Endpoint | Key | Notes | Ev. |
|---|---|---|---|---|
| USITC tariff schedule | `https://hts.usitc.gov/reststop/search?keyword=`, `/exportList?from=&to=&format=JSON`, `/releaseList` | none | Search returns up to 100 rows. Fields: `htsno, indent, description, units[], general, special, other, footnotes[]`. `/releaseList` gives the revision (`2026HTSRev24`, current from 12/07/2026). A browser-like invented User-Agent got 403; plain clients got 200. Rechecked while building the connector: a custom product name (`HuntScoutEngine/0.1 ...`) also got 403 "Access Denied" from the edge, while the HTTP library's own default (`curl/...`, `python-httpx/...`) got 200. The connector therefore sends the library default and never imitates a browser. | A |
| CPSC recalls | `https://www.saferproducts.gov/RestWebServices/Recall?format=json&` with `ProductName`, `RecallTitle`, `RecallDescription`, `Hazard`, `RecallDateStart`, `RecallDateEnd` (yyyy-MM-dd) and others | none | A misspelled parameter returns **all** recalls. Fields: `RecallID, RecallNumber, RecallDate, Title, Description, URL, Products[], Hazards[], Remedies[], ManufacturerCountries[]`. | A |
| Wikimedia pageviews | `https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/{Title}/{daily|monthly}/{YYYYMMDD}/{YYYYMMDD}` | none | Data from 1 July 2015, CC0. A descriptive User-Agent is required and browser-like ones are prohibited. Title lookup: `https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch=`; the connector uses `action=opensearch&search=&limit=5&namespace=0&redirects=resolve`, which answers `[words, [titles], [summaries], [links]]` (called for real on 2026-12-23: "garlic press" gave "Garlic press" first). A concept can resolve to the wrong article, so the screen offers the other matches. | A |
| Frankfurter exchange rates | `https://api.frankfurter.dev/v1/latest?base=USD&symbols=CNY`, `/v1/{date}?...` | none | European Central Bank reference rates; free for commercial use, no service level. | A |
| openFDA | `https://api.fda.gov` (`/device/recall.json`, `/food/enforcement.json`, `/cosmetic/event.json`) | optional | 1,000 requests a day without a key; CC0. | A |
| Federal Register | `https://www.federalregister.gov/api/v1/documents.json` with `conditions[term]`, `conditions[type][]`, `conditions[publication_date][gte]` | none | For tariff notices. | A |
| USPTO trademark status | `https://tsdrapi.uspto.gov/ts/cd/casestatus/sn{serial}/...` | free key | Lookup by serial or registration number **only**. No free API searches by mark text; manual search at https://tmsearch.uspto.gov/. | A |

### Findings that change the plan

- **Which additional duties apply cannot be read from the tariff schedule API.** Sampled consumer-goods lines (8205.51.30, 3924.10.40, 7323.93.00) carried no Section 301, Section 232 or reciprocal-tariff footnotes. The Chapter 99 headings themselves can be read by number: `search?keyword=9903.88.03` returns the heading with its scope text and `general: "The duty provided in the applicable subheading + 25%"` (called for real on 2026-12-23). So the API gives the base rate and the text of a named heading; deciding that a heading applies to a product stays with the user.
- **eBay Browse production access is for approved partners** and its licence forbids price modelling (sections 8.1(d), 9.5). Not used.
- **Google Trends** has only an application-only alpha API; unofficial libraries are unsanctioned. Not used. Wikimedia pageviews is the free interest and seasonality signal instead.

## Amazon US fee schedules

Read on Amazon-owned pages on 2026-12-23 (A) through the public help content at `https://sellercentral.amazon.com/help/hub/reference/external/<ID>` (`SC/<ID>` below). The fulfilment, referral and storage tables are transcribed into `apps/api/src/huntscout/modules/profitlab/templates/` as **draft** tables that the workspace admin confirms against the source before use.

- **Fulfilment fees:** `SC/GABBX6GZPA8MSZGW` and `SC/GPDC3KPYAGDTVDJP`. Peak rates apply 15 Oct 2026 to 14 Jan 2027; 2027 rates start 15 Jan 2027 (announced 5 Nov 2026).
- **Size tiers and dimensional weight:** `SC/GG5KW835AHDJCH8W`, `SC/G53Z9EKF8VVZVH29`, `SC/GEVWP48HPBLEFJEY`. Dimensional weight is L × W × H ÷ 139, with a 2 in minimum width and height for bulky and oversize. Small standard and the heaviest tier use unit weight; other tiers use the greater of unit and dimensional weight.
- **Price bands:** exactly $10 and exactly $50 fall in the $10 to $50 band. From 15 Jan 2027 five categories (Automotive and Powersports, Compact Appliances, Computers, Musical Instruments and AV Production, Media) no longer get the under-$10 rates (`SC/GMUTB89XM7AATPR3`). **Not modelled.**
- **Fuel and logistics surcharge:** 3.5% on fulfilment fees since 17 Apr 2026. How it is rounded is not stated; for 2027 the percentage is stated in some footnotes only.
- **Referral fees:** `SC/GTG4BAWSY39Z98Z3`, identical on https://sell.amazon.com/pricing. No effective dates stated.
- **Storage:** `SC/G3EDYEF6KUCFQTNM` (monthly, until 31 Jan 2027), `SC/GJQNPA23YWVA4SBD` (aged inventory), `SC/GVZX6EAEL2KZ3SGA` (unified age-based fee from 1 Feb 2027).
- **Refund administration fee:** lesser of $5 or 20% of the referral fee, confirmed (`SC/GDC3U6FWF4JJJJC7`).
- **Selling plan:** Professional $39.99 a month (`SC/G67WTAUHB9TQ9M6U`).

Read but **not** seeded (enter as inputs for now):

| Fee | Values | Source |
|---|---|---|
| Inbound placement, minimal splits, per unit | Small standard 0.14 to 0.32; large standard from 0.20 to 0.40 (up to 12 oz) through 0.55 to 1.90 (15 to 20 lb); bulky 1.10 to 6.50 by weight. Amazon-optimised splits: no fee. | `SC/GC3Q44PBK8BXQW3Z` |
| Low-inventory-level fee, per unit, by days of supply (0 to 14 / 14 to 21 / 21 to 28) | Small standard 0.89 / 0.63 / 0.32; large standard up to 3 lb 0.97 / 0.70 / 0.36; 3 to 20 lb 1.11 / 0.87 / 0.47 | `SC/GV43F6S76Y9DHYRH` |
| Returns processing (non-apparel) | Charged only on returns above a category threshold: Home and Kitchen 8.1%, Tools 8.7%, Sports 8.7%, Toys 4.7%, Pet 10.2%, Beauty and Health 5.5%, Baby 9.3%, Office 4.4%, Lawn and Garden 7.7%, Automotive 9.1%. Per unit 1.78 to 2.21 (small standard), 2.36 to 4.73 (large standard up to 3 lb), then 5.00 + 0.05 per 4 oz. | `SC/GZGEQLTM3RZXUV6T` |
| Aged inventory surcharge until 31 Jan 2027 | Per cubic foot: 181 to 210 days 0.50, 211 to 240 1.00, 241 to 270 1.50, 271 to 300 5.45, 301 to 330 5.70, 331 to 365 5.90, 366 to 455 6.90, 456+ 7.90 | `SC/GJQNPA23YWVA4SBD` |

Not found: 2027 holiday peak rates; exact inbound placement rate per region; dangerous-goods fulfilment tables were not transcribed.
