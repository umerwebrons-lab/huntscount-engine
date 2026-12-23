"""Amazon Selling Partner API, for the owner's own seller account.

Official documentation: https://developer-docs.amazon/sp-api/ and the models at
https://github.com/amzn/selling-partner-api-models (Catalog Items 2022-04-01, Product
Pricing v0). Field names below are the ones in those models.

What it reads: one catalog item (name, brand, category, top-level sales rank, package size
and weight), the offers on an item (Buy Box price, lowest price, number of offers) and a
keyword search of the catalog. What Amazon does not publish here, and so is never filled
in: star rating, review count and any sales figure.

Until a real call with a real account succeeds this connector is unproven: its parsing is
tested against payloads shaped like the published models, not against live answers.
"""

import hashlib
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

from pydantic import BaseModel

from huntscout.modules.providers import http

KEY = "amazon_sp_api"
HOST = "https://sellingpartnerapi-na.amazon.com"
LWA_URL = "https://api.amazon.com/auth/o2/token"
US = "ATVPDKIKX0DER"
PAGE = "https://www.amazon.com/dp/"
# The format Amazon asks for: application/version (Language=...). Nothing about the owner.
USER_AGENT = "HuntScoutEngine/0.1 (Language=Python)"
SEARCH_SIZE = 20

_FOUR = Decimal("0.0001")
_CENTS = Decimal("0.01")
# Exact definitions: 1 in = 2.54 cm, 1 lb = 0.45359237 kg = 16 oz.
_TO_INCHES = {
    "inches": Decimal(1),
    "feet": Decimal(12),
    "centimeters": 1 / Decimal("2.54"),
    "millimeters": 1 / Decimal("25.4"),
    "meters": 100 / Decimal("2.54"),
}
_TO_POUNDS = {
    "pounds": Decimal(1),
    "ounces": Decimal(1) / 16,
    "kilograms": 1 / Decimal("0.45359237"),
    "grams": 1 / Decimal("453.59237"),
}


@dataclass(frozen=True)
class Credentials:
    client_id: str
    client_secret: str
    refresh_token: str

    @classmethod
    def from_values(cls, values: dict[str, str]) -> "Credentials":
        return cls(values["client_id"], values["client_secret"], values["refresh_token"])


# Access tokens last about an hour. They live in this process's memory only: never in the
# database, a log or an error. The key is a digest, so the secrets are not kept as dict keys.
_tokens: dict[str, tuple[str, float]] = {}


def reset_tokens() -> None:
    _tokens.clear()


def _explain(exc: http.ProviderError, signing_in: bool) -> http.ProviderError:
    """Says what a refusal from Amazon most likely means, without echoing anything it sent."""
    status = exc.status
    if signing_in and status in (400, 401):
        detail = (
            f"Amazon did not accept the credentials (status {status}). "
            "Check the client ID, the client secret and the refresh token."
        )
    elif status in (401, 403):
        detail = (
            f"Amazon refused the request (status {status}). The app may lack the role this "
            "call needs, or its authorisation was withdrawn."
        )
    elif status == 429:
        detail = "Amazon is limiting requests from this account. Wait a minute, then retry."
    else:
        return exc
    return http.ProviderError(detail, status)


def _token(credentials: Credentials) -> str:
    digest = hashlib.sha256(
        "\x1f".join((credentials.client_id, credentials.refresh_token)).encode()
    ).hexdigest()
    cached = _tokens.get(digest)
    if cached and cached[1] > time.monotonic():
        return cached[0]
    try:
        response = http.request_json(
            KEY,
            "POST",
            LWA_URL,
            data={
                "grant_type": "refresh_token",
                "refresh_token": credentials.refresh_token,
                "client_id": credentials.client_id,
                "client_secret": credentials.client_secret,
            },
            headers={"User-Agent": USER_AGENT},
        )
    except http.ProviderError as exc:
        raise _explain(exc, signing_in=True) from exc
    data = response.data if isinstance(response.data, dict) else {}
    token = data.get("access_token")
    if not isinstance(token, str) or not token:
        raise http.ProviderError("Amazon's sign-in answer had no access token.", response.status)
    seconds = data.get("expires_in")
    lifetime = float(seconds) if isinstance(seconds, int | Decimal) and seconds > 120 else 120.0
    _tokens[digest] = (token, time.monotonic() + lifetime - 60)
    return token


def _get(
    credentials: Credentials, path: str, params: dict[str, str], not_found: str | None = None
) -> Any:
    headers = {
        "x-amz-access-token": _token(credentials),
        "x-amz-date": datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"),
        "User-Agent": USER_AGENT,
    }
    try:
        return http.get_json(
            KEY, HOST + path, params=params, headers=headers, not_found=not_found
        ).data
    except http.ProviderError as exc:
        raise _explain(exc, signing_in=False) from exc


# --- parsing -------------------------------------------------------------------------------


def _text(value: object, limit: int) -> str:
    """Outside text, on one line and cut to length. It is shown as plain text only."""
    return " ".join(value.split())[:limit] if isinstance(value, str) else ""


def _dicts(value: object) -> list[dict[str, Any]]:
    return [entry for entry in value if isinstance(entry, dict)] if isinstance(value, list) else []


def _for_us(value: object) -> dict[str, Any]:
    """The entry for the US marketplace from a per-marketplace list, or nothing."""
    entries = _dicts(value)
    return next((e for e in entries if e.get("marketplaceId") == US), entries[0] if entries else {})


def _measure(value: object, factors: dict[str, Decimal]) -> Decimal | None:
    """A size or weight in our unit. An unknown unit is left out rather than guessed."""
    if not isinstance(value, dict):
        return None
    amount, unit = value.get("value"), value.get("unit")
    if isinstance(amount, bool) or not isinstance(amount, int | Decimal):
        return None
    factor = factors.get(unit.strip().lower()) if isinstance(unit, str) else None
    if factor is None or amount < 0:
        return None
    converted = (Decimal(amount) * factor).quantize(_FOUR, ROUND_HALF_UP)
    return converted if converted <= Decimal("99999") else None


class CatalogItem(BaseModel):
    asin: str
    title: str
    brand: str
    category: str
    # The rank in the item's top-level category, which is what "Best Sellers Rank" means.
    rank: int | None
    rank_category: str
    # Size and weight of the packaged unit when Amazon gives it, otherwise of the bare item.
    measured: Literal["package", "item"] | None
    weight_lb: Decimal | None
    length_in: Decimal | None
    width_in: Decimal | None
    height_in: Decimal | None


def parse_item(raw: object) -> CatalogItem | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("asin"), str):
        return None
    summary = _for_us(raw.get("summaries"))
    ranks = _dicts(_for_us(raw.get("salesRanks")).get("displayGroupRanks"))
    top = next((r for r in ranks if isinstance(r.get("rank"), int) and r["rank"] >= 1), None)
    browse = summary.get("browseClassification")
    category = (
        _text(summary.get("websiteDisplayGroupName"), 200)
        or (_text(top.get("title"), 200) if top else "")
        or (_text(browse.get("displayName"), 200) if isinstance(browse, dict) else "")
    )
    dimensions = _for_us(raw.get("dimensions"))
    measured: Literal["package", "item"] | None = None
    sizes: dict[str, Decimal | None] = dict.fromkeys(("weight", "length", "width", "height"))
    parts: tuple[Literal["package", "item"], ...] = ("package", "item")
    for part in parts:
        block = dimensions.get(part)
        if not isinstance(block, dict):
            continue
        found = {
            "weight": _measure(block.get("weight"), _TO_POUNDS),
            "length": _measure(block.get("length"), _TO_INCHES),
            "width": _measure(block.get("width"), _TO_INCHES),
            "height": _measure(block.get("height"), _TO_INCHES),
        }
        if any(value is not None for value in found.values()):
            measured, sizes = part, found
            break
    return CatalogItem(
        asin=raw["asin"].upper()[:10],
        title=_text(summary.get("itemName"), 500),
        brand=_text(summary.get("brand"), 120),
        category=category,
        rank=top["rank"] if top else None,
        rank_category=_text(top.get("title"), 200) if top else "",
        measured=measured,
        weight_lb=sizes["weight"],
        length_in=sizes["length"],
        width_in=sizes["width"],
        height_in=sizes["height"],
    )


class SearchResult(BaseModel):
    query: str
    # How many items Amazon says match; at most 1,000 can ever be paged through.
    total: int
    items: list[CatalogItem]


def parse_search(payload: object, query: str) -> SearchResult:
    data = payload if isinstance(payload, dict) else {}
    items = [item for raw in _dicts(data.get("items")) if (item := parse_item(raw))]
    total = data.get("numberOfResults")
    return SearchResult(
        query=query,
        total=total if isinstance(total, int) and total >= 0 else len(items),
        items=items[:SEARCH_SIZE],
    )


def _usd(value: object) -> Decimal | None:
    """An amount in US dollars. Another currency, or no currency, is not treated as dollars."""
    if not isinstance(value, dict) or value.get("CurrencyCode") != "USD":
        return None
    amount = value.get("Amount")
    if isinstance(amount, bool) or not isinstance(amount, int | Decimal) or amount < 0:
        return None
    return Decimal(amount).quantize(_CENTS, ROUND_HALF_UP)


def _new(entries: object) -> list[dict[str, Any]]:
    return [e for e in _dicts(entries) if str(e.get("condition", "")).lower() == "new"]


class Offers(BaseModel):
    asin: str
    # Offers for the item in new condition.
    offer_count: int | None
    # What a shopper pays, shipping included: the Buy Box when there is one, otherwise the
    # lowest new offer.
    price: Decimal | None
    price_basis: Literal["buy_box", "lowest_offer"] | None


def parse_offers(payload: object, asin: str) -> Offers:
    data = payload if isinstance(payload, dict) else {}
    result = data.get("payload")
    summary = result.get("Summary") if isinstance(result, dict) else None
    summary = summary if isinstance(summary, dict) else {}
    count = summary.get("TotalOfferCount")

    price: Decimal | None = None
    basis: Literal["buy_box", "lowest_offer"] | None = None
    for entry in _new(summary.get("BuyBoxPrices")):
        price = _usd(entry.get("LandedPrice"))
        if price is not None:
            basis = "buy_box"
            break
    if price is None:
        landed = [p for e in _new(summary.get("LowestPrices")) if (p := _usd(e.get("LandedPrice")))]
        if landed:
            price, basis = min(landed), "lowest_offer"
    return Offers(
        asin=asin,
        offer_count=count
        if isinstance(count, int) and not isinstance(count, bool) and count >= 0
        else None,
        price=price,
        price_basis=basis,
    )


# --- calls ---------------------------------------------------------------------------------

_ITEM_DATA = "summaries,salesRanks,dimensions"


def item(credentials: Credentials, asin: str) -> CatalogItem:
    payload = _get(
        credentials,
        f"/catalog/2022-04-01/items/{asin}",
        {"marketplaceIds": US, "includedData": _ITEM_DATA},
        not_found="Amazon has no item with this ASIN in the US marketplace.",
    )
    found = parse_item(payload)
    if found is None:
        raise http.ProviderError("Amazon's answer did not describe an item.")
    return found


def offers(credentials: Credentials, asin: str) -> Offers:
    payload = _get(
        credentials,
        f"/products/pricing/v0/items/{asin}/offers",
        {"MarketplaceId": US, "ItemCondition": "New", "CustomerType": "Consumer"},
        not_found="Amazon has no offers listed for this ASIN.",
    )
    return parse_offers(payload, asin)


def search(credentials: Credentials, words: str, size: int = SEARCH_SIZE) -> SearchResult:
    payload = _get(
        credentials,
        "/catalog/2022-04-01/items",
        {
            # The API takes a comma-separated list of keywords; a comma typed by a person
            # would split the phrase, so it travels as a space.
            "keywords": words.replace(",", " "),
            "marketplaceIds": US,
            "includedData": "summaries,salesRanks",
            "pageSize": str(size),
        },
    )
    return parse_search(payload, words)


def check(credentials: Credentials) -> str:
    """Signs in and makes the smallest real catalog search."""
    found = search(credentials, "garlic press", size=1)
    return f"Signed in and searched the catalog: {found.total:,} results for a test search."
