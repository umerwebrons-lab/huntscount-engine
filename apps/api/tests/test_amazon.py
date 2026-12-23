"""The Amazon Selling Partner API adapter, against stand-in answers shaped like Amazon's models.

No test here reaches Amazon. A real account is needed to prove the adapter live.
"""

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest

from huntscout.modules.providers import http
from huntscout.modules.providers.connectors import spapi

API = "/api/v1"
US = "ATVPDKIKX0DER"
TODAY = datetime.now(UTC).date()
SECRETS = {
    "client_id": "amzn1.client-id",
    "client_secret": "cs-secret-value",
    "refresh_token": "rt-secret-value",
}

ITEM = {
    "asin": "B0AAAAAAA1",
    "summaries": [
        {
            "marketplaceId": US,
            "brand": "Zest",
            "itemName": "Garlic   Press Pro <b>bold</b>",
            "itemClassification": "BASE_PRODUCT",
            "websiteDisplayGroupName": "Kitchen",
            "browseClassification": {"displayName": "Garlic Presses", "classificationId": "289754"},
        }
    ],
    "salesRanks": [
        {
            "marketplaceId": US,
            "classificationRanks": [
                {"classificationId": "289754", "title": "Garlic Presses", "rank": 4}
            ],
            "displayGroupRanks": [
                {
                    "websiteDisplayGroup": "kitchen_display",
                    "title": "Kitchen & Dining",
                    "rank": 2950,
                }
            ],
        }
    ],
    "dimensions": [
        {
            "marketplaceId": US,
            "item": {"weight": {"unit": "pounds", "value": 0.4}},
            "package": {
                "height": {"unit": "centimeters", "value": 5.08},
                "length": {"unit": "inches", "value": 8.5},
                "width": {"unit": "inches", "value": 3},
                "weight": {"unit": "kilograms", "value": 0.45359237},
            },
        }
    ],
}
BARE = {"asin": "B0AAAAAAA9", "summaries": [{"marketplaceId": US, "itemName": "Plain press"}]}
SEARCH = {"numberOfResults": 37, "pagination": {"nextToken": "next"}, "items": [ITEM, BARE]}


def wire(payload: object) -> object:
    """The payload as the adapter really receives it: decimals parsed exactly, never floats."""
    return json.loads(json.dumps(payload), parse_float=Decimal)


def money(amount: float, currency: str = "USD") -> dict:
    return {"CurrencyCode": currency, "Amount": amount}


def offers_payload(buy_box: bool = True, currency: str = "USD") -> dict:
    summary: dict = {
        "TotalOfferCount": 4,
        "NumberOfOffers": [{"condition": "new", "fulfillmentChannel": "Amazon", "OfferCount": 3}],
        "LowestPrices": [
            {
                "condition": "used",
                "fulfillmentChannel": "Merchant",
                "LandedPrice": money(9.0),
                "ListingPrice": money(9.0),
            },
            {
                "condition": "new",
                "fulfillmentChannel": "Merchant",
                "LandedPrice": money(17.25, currency),
                "ListingPrice": money(13.26, currency),
                "Shipping": money(3.99, currency),
            },
            {
                "condition": "new",
                "fulfillmentChannel": "Amazon",
                "LandedPrice": money(15.49, currency),
                "ListingPrice": money(15.49, currency),
            },
        ],
    }
    if buy_box:
        summary["BuyBoxPrices"] = [
            {
                "condition": "New",
                "LandedPrice": money(16.99),
                "ListingPrice": money(16.99),
                "Shipping": money(0.0),
            }
        ]
    return {
        "payload": {
            "ASIN": "B0AAAAAAA1",
            "status": "Success",
            "ItemCondition": "New",
            "marketplaceId": US,
            "Summary": summary,
            "Offers": [],
        }
    }


class Amazon:
    """A stand-in for Amazon's sign-in and API hosts, recording every request."""

    def __init__(self) -> None:
        self.seen: list[httpx.Request] = []
        self.sign_in_status = 200
        self.refuse: dict[str, int] = {}

    def paths(self) -> list[str]:
        return [request.url.path for request in self.seen]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.seen.append(request)
        host, path = request.url.host, request.url.path
        if host == "api.amazon.com":
            assert (request.method, path) == ("POST", "/auth/o2/token")
            if self.sign_in_status != 200:
                return httpx.Response(
                    self.sign_in_status,
                    json={"error": "invalid_grant", "error_description": "secret internal detail"},
                )
            return httpx.Response(
                200,
                json={"access_token": "Atza|live", "token_type": "bearer", "expires_in": 3600},
            )
        assert host == "sellingpartnerapi-na.amazon.com", request.url
        assert request.headers["x-amz-access-token"] == "Atza|live"
        for prefix, status in self.refuse.items():
            if path.startswith(prefix):
                body = {"errors": [{"code": "Unauthorized", "message": "secret internal detail"}]}
                return httpx.Response(status, json=body)
        if path == "/catalog/2022-04-01/items":
            return httpx.Response(200, json=SEARCH)
        if path.startswith("/catalog/2022-04-01/items/"):
            asin = path.rsplit("/", 1)[1]
            if asin == "B0ZZZZZZZZ":
                return httpx.Response(404, json={"errors": [{"code": "NOT_FOUND", "message": "x"}]})
            return httpx.Response(200, json={**ITEM, "asin": asin})
        if path.startswith("/products/pricing/v0/items/"):
            return httpx.Response(200, json=offers_payload())
        raise AssertionError(f"unexpected request to {request.url}")


@pytest.fixture
def amazon(offline):
    stand_in = Amazon()
    http.transport = httpx.MockTransport(stand_in)
    return stand_in


@pytest.fixture
def team(client, register):
    owner, researcher, viewer = (
        register(f"{name}@example.com") for name in ("olive", "rita", "vera")
    )
    org = owner.create_org("Amazon")
    researcher.join(owner, org, "researcher")
    viewer.join(owner, org, "viewer")
    return client, org, owner, researcher, viewer


def connect(client, owner, org):
    response = client.put(
        f"{API}/providers/amazon_sp_api/credential",
        json={"values": SECRETS},
        headers=owner.headers(org),
    )
    assert response.status_code == 200, response.text
    return response.json()


def source(client, account, org):
    listed = client.get(f"{API}/providers", headers=account.headers(org)).json()
    return next(p for p in listed if p["key"] == "amazon_sp_api")


def add(client, account, org, asin="B0AAAAAAA1"):
    response = client.post(f"{API}/products", json={"asin": asin}, headers=account.headers(org))
    assert response.status_code == 201, response.text


# --- reading Amazon's answers --------------------------------------------------------------


def test_a_catalog_item_is_read_with_the_package_converted_to_inches_and_pounds():
    item = spapi.parse_item(wire(ITEM))
    assert item is not None
    assert (item.asin, item.brand, item.category) == ("B0AAAAAAA1", "Zest", "Kitchen")
    # Outside text is kept as plain text on one line; the browser never renders it as markup.
    assert item.title == "Garlic Press Pro <b>bold</b>"
    # The top-level category rank, not the rank inside a sub-category.
    assert (item.rank, item.rank_category) == (2950, "Kitchen & Dining")
    assert item.measured == "package"
    assert (item.height_in, item.length_in, item.width_in) == (
        Decimal("2.0000"),
        Decimal("8.5000"),
        Decimal("3.0000"),
    )
    assert item.weight_lb == Decimal("1.0000")


def test_what_amazon_does_not_give_stays_missing():
    bare = spapi.parse_item(wire(BARE))
    assert bare is not None
    assert (bare.title, bare.brand, bare.category) == ("Plain press", "", "")
    assert (bare.rank, bare.measured, bare.weight_lb, bare.length_in) == (None, None, None, None)

    odd = {
        "asin": "B0AAAAAAA2",
        "salesRanks": [{"marketplaceId": US, "classificationRanks": [{"title": "Sub", "rank": 9}]}],
        "dimensions": [
            {
                "marketplaceId": US,
                "package": {"length": {"unit": "cubits", "value": 2}, "weight": {"value": 3}},
                "item": {
                    "weight": {"unit": "Ounces", "value": 8},
                    "width": {"unit": "feet", "value": -1},
                },
            }
        ],
    }
    item = spapi.parse_item(wire(odd))
    assert item is not None
    # A sub-category rank is not passed off as the Best Sellers Rank.
    assert item.rank is None
    # An unknown unit is not guessed, so the package is skipped and the bare item is used.
    assert (item.measured, item.weight_lb, item.length_in, item.width_in) == (
        "item",
        Decimal("0.5000"),
        None,
        None,
    )
    for junk in (None, [], "x", {"asin": 5}, {}):
        assert spapi.parse_item(junk) is None
    assert spapi.parse_search({"items": "nope"}, "q").items == []


def test_the_price_is_the_buy_box_or_else_the_lowest_new_offer_with_shipping():
    with_box = spapi.parse_offers(wire(offers_payload()), "B0AAAAAAA1")
    assert (with_box.price, with_box.price_basis, with_box.offer_count) == (
        Decimal("16.99"),
        "buy_box",
        4,
    )
    without = spapi.parse_offers(wire(offers_payload(buy_box=False)), "B0AAAAAAA1")
    # The used offer at 9.00 is ignored; 15.49 beats 17.25 once shipping is counted.
    assert (without.price, without.price_basis) == (Decimal("15.49"), "lowest_offer")
    # An amount in another currency is not read as dollars.
    foreign = spapi.parse_offers(wire(offers_payload(buy_box=False, currency="CAD")), "B0AAAAAAA1")
    assert (foreign.price, foreign.price_basis, foreign.offer_count) == (None, None, 4)
    empty = spapi.parse_offers({"payload": {"Summary": {"TotalOfferCount": "many"}}}, "B0AAAAAAA1")
    assert (empty.price, empty.offer_count) == (None, None)
    assert spapi.parse_offers(None, "B0AAAAAAA1").price is None


# --- connecting ----------------------------------------------------------------------------


def test_amazon_is_live_only_after_a_real_call_with_the_workspaces_own_credentials(team, amazon):
    client, org, owner, researcher, viewer = team
    test = f"{API}/providers/amazon_sp_api/test"
    assert source(client, viewer, org)["state"] == "awaiting_credentials"
    unconnected = client.post(test, headers=owner.headers(org))
    assert (unconnected.status_code, unconnected.json()["code"]) == (409, "awaiting_credentials")
    assert amazon.seen == []

    refused = client.put(
        f"{API}/providers/amazon_sp_api/credential",
        json={"values": SECRETS},
        headers=researcher.headers(org),
    )
    assert refused.status_code == 403
    saved = connect(client, owner, org)
    # Stored is not the same as working.
    assert (saved["state"], saved["has_credential"]) == ("unverified", True)

    checked = client.post(test, headers=owner.headers(org))
    assert checked.status_code == 200, checked.text
    body = checked.json()
    assert (body["ok"], body["detail"]) == (
        True,
        "Signed in and searched the catalog: 37 results for a test search.",
    )
    assert body["provider"]["state"] == "verified_live"
    assert body["provider"]["calls_30d"] == 2  # the sign-in and the search

    sign_in, search = amazon.seen
    assert (sign_in.url.host, search.url.host) == (
        "api.amazon.com",
        "sellingpartnerapi-na.amazon.com",
    )
    form = sign_in.content.decode()
    assert "grant_type=refresh_token" in form and "refresh_token=rt-secret-value" in form
    assert search.url.params["marketplaceIds"] == US
    assert search.url.params["pageSize"] == "1"
    for request in amazon.seen:
        agent = request.headers["user-agent"]
        assert agent == "HuntScoutEngine/0.1 (Language=Python)"
        assert "@" not in agent and "example.com" not in agent

    # The access token is reused while it is fresh: a second check signs in no more.
    assert client.post(test, headers=owner.headers(org)).json()["ok"] is True
    assert amazon.paths().count("/auth/o2/token") == 1

    # No secret comes back from any endpoint or lands in the audit log.
    log = client.get(f"{API}/audit-log", headers=owner.headers(org))
    for response in (checked, log, client.get(f"{API}/providers", headers=owner.headers(org))):
        for secret in ("cs-secret-value", "rt-secret-value", "Atza|live"):
            assert secret not in response.text


def test_refused_credentials_are_reported_plainly_without_echoing_amazon(team, amazon):
    client, org, owner, _, _ = team
    connect(client, owner, org)
    amazon.sign_in_status = 400
    checked = client.post(f"{API}/providers/amazon_sp_api/test", headers=owner.headers(org))
    assert checked.status_code == 200
    body = checked.json()
    assert body["ok"] is False
    assert body["detail"] == (
        "Amazon did not accept the credentials (status 400). "
        "Check the client ID, the client secret and the refresh token."
    )
    assert body["provider"]["state"] == "failing"
    assert "secret internal detail" not in checked.text
    assert amazon.paths() == ["/auth/o2/token"]

    # Removing the credential takes the source back to waiting, and nothing more is called.
    removed = client.delete(f"{API}/providers/amazon_sp_api/credential", headers=owner.headers(org))
    assert removed.status_code == 204
    assert source(client, owner, org)["state"] == "awaiting_credentials"


# --- refreshing a product ------------------------------------------------------------------


def test_a_refresh_records_what_amazon_says_as_todays_observed_reading(team, amazon):
    client, org, owner, researcher, viewer = team
    connect(client, owner, org)
    last_week = (TODAY - timedelta(days=7)).isoformat()
    imported = client.post(
        f"{API}/imports",
        json={
            "filename": "tool.csv",
            "content": (
                "ASIN,Title,Price,Reviews,Monthly Sales\nB0AAAAAAA1,Old name,19.99,1240,900\n"
            ),
            "mapping": {
                "asin": "ASIN",
                "title": "Title",
                "price": "Price",
                "review_count": "Reviews",
                "monthly_sales": "Monthly Sales",
            },
            "source_label": "Tool export",
            "observed_on": last_week,
        },
        headers=researcher.headers(org),
    )
    assert imported.status_code == 201, imported.text

    url = f"{API}/products/B0AAAAAAA1/refresh"
    assert client.post(url, headers=viewer.headers(org)).status_code == 403
    refreshed = client.post(url, headers=researcher.headers(org))
    assert refreshed.status_code == 200, refreshed.text
    body = refreshed.json()
    product = body["product"]
    assert (product["title"], product["brand"], product["category"]) == (
        "Garlic Press Pro <b>bold</b>",
        "Zest",
        "Kitchen",
    )
    assert (product["price"], product["bsr"], product["seller_count"]) == ("16.99", 2950, 4)
    assert (
        product["weight_lb"],
        product["length_in"],
        product["width_in"],
        product["height_in"],
    ) == (
        "1",
        "8.5",
        "3",
        "2",
    )
    assert product["figures"]["price"] == {
        "on": TODAY.isoformat(),
        "source": "amazon_sp_api",
        "label": "Amazon Selling Partner API",
        "data_class": "observed",
    }
    # What Amazon does not publish keeps its earlier value and its earlier source.
    assert (product["review_count"], product["monthly_sales"], product["rating"]) == (
        1240,
        900,
        None,
    )
    assert product["figures"]["review_count"]["label"] == "Tool export"
    assert product["figures"]["monthly_sales"]["data_class"] == "provider_estimate"
    assert [(s["source"], s["price"]) for s in body["history"]] == [
        ("csv_import", "19.99"),
        ("amazon_sp_api", "16.99"),
    ]
    assert body["notes"] == [
        "The rank is in Kitchen & Dining.",
        "The price is the Buy Box price for a new item, shipping included.",
        "Amazon does not publish ratings, review counts or sales through this API, so those "
        "figures were not touched.",
    ]
    assert amazon.paths() == [
        "/auth/o2/token",
        "/catalog/2022-04-01/items/B0AAAAAAA1",
        "/products/pricing/v0/items/B0AAAAAAA1/offers",
    ]
    offers = amazon.seen[-1]
    assert (offers.url.params["MarketplaceId"], offers.url.params["ItemCondition"]) == (US, "New")

    # The same day again replaces today's reading instead of adding one.
    again = client.post(url, headers=researcher.headers(org)).json()
    assert len(again["history"]) == 2
    log = client.get(f"{API}/audit-log", headers=owner.headers(org)).json()
    assert [e["target"] for e in log if e["action"] == "catalog.amazon_refreshed"] == [
        "B0AAAAAAA1",
        "B0AAAAAAA1",
    ]
    assert source(client, owner, org)["state"] == "verified_live"


def test_a_refresh_without_the_pricing_role_still_reads_the_catalog_and_says_so(team, amazon):
    client, org, owner, researcher, _ = team
    connect(client, owner, org)
    add(client, researcher, org)
    amazon.refuse["/products/pricing"] = 403
    response = client.post(f"{API}/products/B0AAAAAAA1/refresh", headers=researcher.headers(org))
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["product"]["price"], body["product"]["seller_count"]) == (None, None)
    assert body["product"]["bsr"] == 2950
    assert body["notes"][0] == (
        "Price and number of offers were not read. Amazon refused the request (status 403). "
        "The app may lack the role this call needs, or its authorisation was withdrawn."
    )
    assert "secret internal detail" not in response.text


def test_a_refresh_needs_a_connection_a_tracked_product_and_an_item_amazon_knows(team, amazon):
    client, org, owner, researcher, _ = team
    add(client, researcher, org)
    add(client, researcher, org, "B0ZZZZZZZZ")
    unconnected = client.post(f"{API}/products/B0AAAAAAA1/refresh", headers=researcher.headers(org))
    assert (unconnected.status_code, unconnected.json()["code"]) == (409, "awaiting_credentials")
    assert amazon.seen == []

    connect(client, owner, org)
    untracked = client.post(f"{API}/products/B0BBBBBBB7/refresh", headers=researcher.headers(org))
    assert untracked.status_code == 404
    assert amazon.seen == []
    unknown = client.post(f"{API}/products/B0ZZZZZZZZ/refresh", headers=researcher.headers(org))
    assert (unknown.status_code, unknown.json()["code"]) == (404, "not_found_at_source")
    assert unknown.json()["detail"] == (
        "Amazon Selling Partner API (your seller account): "
        "Amazon has no item with this ASIN in the US marketplace."
    )
    detail = client.get(f"{API}/products/B0ZZZZZZZZ", headers=researcher.headers(org)).json()
    assert (detail["history"], detail["product"]["title"]) == ([], "")

    amazon.refuse["/catalog"] = 429
    limited = client.post(f"{API}/products/B0AAAAAAA1/refresh", headers=researcher.headers(org))
    assert (limited.status_code, limited.json()["code"]) == (502, "source_unavailable")
    assert "Amazon is limiting requests" in limited.json()["detail"]


# --- searching the catalog -----------------------------------------------------------------


def test_a_catalog_search_marks_what_is_tracked_and_a_repeat_makes_no_call(team, amazon):
    client, org, owner, researcher, viewer = team
    url = f"{API}/amazon/search"
    unconnected = client.get(url, params={"q": "garlic press"}, headers=researcher.headers(org))
    assert (unconnected.status_code, unconnected.json()["code"]) == (409, "awaiting_credentials")
    connect(client, owner, org)
    add(client, researcher, org)

    assert (
        client.get(url, params={"q": "garlic press"}, headers=viewer.headers(org)).status_code
        == 403
    )
    found = client.get(url, params={"q": "Garlic,  press"}, headers=researcher.headers(org))
    assert found.status_code == 200, found.text
    body = found.json()
    assert (body["total"], body["data_class"], body["source"]["cached"]) == (37, "observed", False)
    assert body["source"]["url"] == "https://www.amazon.com/s?k=Garlic%2C+press"
    assert [(i["asin"], i["in_catalog"], i["rank"]) for i in body["items"]] == [
        ("B0AAAAAAA1", True, 2950),
        ("B0AAAAAAA9", False, None),
    ]
    search = amazon.seen[-1]
    # A typed comma would split the phrase into separate keywords, so it travels as a space.
    assert search.url.params["keywords"] == "Garlic  press"
    assert search.url.params["includedData"] == "summaries,salesRanks"

    calls = len(amazon.seen)
    again = client.get(url, params={"q": "garlic, press"}, headers=researcher.headers(org)).json()
    assert again["source"]["cached"] is True
    assert len(amazon.seen) == calls

    for words in ("x", "<script>", "a" * 81, "press; drop table"):
        bad = client.get(url, params={"q": words}, headers=researcher.headers(org))
        assert bad.status_code == 422
    assert len(amazon.seen) == calls


def test_one_workspaces_amazon_account_is_never_used_for_another(client, register, amazon):
    alice, bob = register("alice@example.com"), register("bob@example.com")
    org_a, org_b = alice.create_org("A"), bob.create_org("B")
    connect(client, alice, org_a)
    add(client, bob, org_b)
    refresh = client.post(f"{API}/products/B0AAAAAAA1/refresh", headers=bob.headers(org_b))
    assert (refresh.status_code, refresh.json()["code"]) == (409, "awaiting_credentials")
    search = client.get(f"{API}/amazon/search", params={"q": "press"}, headers=bob.headers(org_b))
    assert search.status_code == 409
    assert amazon.seen == []
    assert source(client, bob, org_b)["state"] == "awaiting_credentials"
