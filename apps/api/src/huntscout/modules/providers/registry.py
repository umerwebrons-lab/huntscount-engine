"""Every data source the product knows about, including the ones it deliberately does not use."""

from dataclasses import dataclass
from typing import Literal

Kind = Literal["keyless", "credentials", "manual", "planned", "disabled"]


@dataclass(frozen=True)
class Field:
    name: str
    label: str
    secret: bool = True


@dataclass(frozen=True)
class Provider:
    key: str
    name: str
    gives: str
    kind: Kind
    cost: str
    terms: str
    docs_url: str
    # Why a source is disabled or not built yet, or what to keep in mind when using it.
    note: str = ""
    fields: tuple[Field, ...] = ()


PROVIDERS: tuple[Provider, ...] = (
    Provider(
        key="usitc_hts",
        name="US tariff schedule (USITC)",
        gives="General duty rate and description for a tariff code or product words.",
        kind="keyless",
        cost="Free, no key",
        terms="US government public data.",
        docs_url="https://hts.usitc.gov/",
        note=(
            "Additional duties (Section 301, Section 232, reciprocal tariffs) are not in this "
            "data. Add them yourself from the notices that apply to your product and origin."
        ),
    ),
    Provider(
        key="cpsc_recalls",
        name="US product recalls (CPSC)",
        gives="Recall history for a kind of product: hazard, units, remedy and country of make.",
        kind="keyless",
        cost="Free, no key",
        terms="US government public data.",
        docs_url="https://www.cpsc.gov/Recalls/CPSC-Recalls-Application-Program-Interface-API-Information",
        note=(
            "A search finds recalls whose product name contains your words. "
            "No result is not a safety clearance."
        ),
    ),
    Provider(
        key="frankfurter",
        name="Exchange rates (Frankfurter, ECB data)",
        gives="Daily reference exchange rate between two currencies.",
        kind="keyless",
        cost="Free, no key",
        terms="Open-source service publishing European Central Bank reference rates.",
        docs_url="https://frankfurter.dev/",
        note="A reference rate, not the rate your bank or payment service will charge.",
    ),
    Provider(
        key="wikimedia_pageviews",
        name="Interest over time (Wikipedia page views)",
        gives="Monthly views of a Wikipedia article for three years, and its seasonal pattern.",
        kind="keyless",
        cost="Free, no key",
        terms="Wikimedia Analytics API; data is public domain (CC0).",
        docs_url="https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/",
        note="A proxy for public interest. It is not search volume and not demand on Amazon.",
    ),
    Provider(
        key="amazon_sp_api",
        name="Amazon Selling Partner API (your seller account)",
        gives=(
            "Catalog search; an item's name, brand, category, sales rank, package size and "
            "weight; its Buy Box or lowest price and number of offers."
        ),
        kind="credentials",
        cost="Free for a private app on a Professional seller account",
        terms="Amazon Acceptable Use and Data Protection policies apply.",
        docs_url="https://developer-docs.amazon/sp-api/docs/self-authorization",
        note=(
            "Create a private app in Seller Central (Apps and Services, Develop Apps) with the "
            "Product Listing and Pricing roles, authorise it for your own account, and enter "
            "its three values here. Amazon does not publish ratings, review counts or sales "
            "through this API. Fee estimates and selling restrictions are not read yet. Before "
            "using Amazon data to choose products, read clause 4.5 of Amazon's Acceptable Use "
            "Policy yourself."
        ),
        fields=(
            Field("client_id", "LWA client ID", secret=False),
            Field("client_secret", "LWA client secret"),
            Field("refresh_token", "Refresh token"),
        ),
    ),
    Provider(
        key="csv_import",
        name="Your own files (CSV import)",
        gives="Any product list or export you are entitled to use.",
        kind="manual",
        cost="Free",
        terms="You are responsible for the right to use what you import.",
        docs_url="",
        note=(
            "Load a file under Product Explorer, Import a file. Each import is kept as a dated "
            "reading, so a newer file builds a history. Nothing is fetched on its own."
        ),
    ),
    Provider(
        key="keepa",
        name="Keepa",
        gives="Price and sales-rank history, product discovery.",
        kind="disabled",
        cost="Paid subscription",
        terms="Commercial licence.",
        docs_url="https://keepa.com/#!api",
        note=(
            "Off: this workspace uses free sources only. "
            "History is built from your own tracked snapshots instead."
        ),
    ),
    Provider(
        key="amazon_pa_api",
        name="Amazon Product Advertising API",
        gives="",
        kind="disabled",
        cost="",
        terms="",
        docs_url="",
        note="Off: retired by Amazon, and its successor is not licensed for product research.",
    ),
    Provider(
        key="google_trends",
        name="Google Trends",
        gives="Search interest over time.",
        kind="disabled",
        cost="",
        terms="",
        docs_url="",
        note=(
            "Off: the official API is an invitation-only alpha. "
            "Wikipedia page views are used instead."
        ),
    ),
)

BY_KEY = {provider.key: provider for provider in PROVIDERS}
