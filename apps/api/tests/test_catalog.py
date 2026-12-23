"""The product catalog: reading files, imports, the explorer, history and watchlists."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from huntscout.modules.catalog import csvfile, service

from .conftest import APP_URL

API = "/api/v1"
TODAY = datetime.now(UTC).date()
DAY = TODAY.isoformat()

FILE = (
    "ASIN,Product Name,Brand,Category,Price,Reviews,Rating,BSR,"
    "Monthly Sales,Monthly Revenue,Sellers,Weight\n"
    'B0AAAAAAA1,Garlic Press Pro,Zest,Kitchen & Dining,$19.99,"1,240",4.5,'
    '"#3,210",900,"$17,991.00",3,0.6\n'
    "B0AAAAAAA2,Silicone Spatula Set,Flip,Kitchen & Dining,12.5,85,4.2,15400,2100,26250,1,0.4\n"
    "b0aaaaaaa3,Bamboo Cutting Board,,Kitchen & Dining,34,,N/A,-,,,,\n"
    "NOTANASIN,Broken row,X,Y,1,1,1,1,1,1,1,1\n"
    "B0AAAAAAA4,Bad numbers,Odd,Toys,abc,12.5,9,0,-4,1e400,2,\n"
)
MAPPING = {
    "asin": "ASIN",
    "title": "Product Name",
    "brand": "Brand",
    "category": "Category",
    "price": "Price",
    "review_count": "Reviews",
    "rating": "Rating",
    "bsr": "BSR",
    "monthly_sales": "Monthly Sales",
    "monthly_revenue": "Monthly Revenue",
    "seller_count": "Sellers",
    "weight_lb": "Weight",
}


@pytest.fixture
def team(client, register):
    owner, researcher, viewer = (
        register(f"{name}@example.com") for name in ("olive", "rita", "vera")
    )
    org = owner.create_org("Catalog")
    researcher.join(owner, org, "researcher")
    viewer.join(owner, org, "viewer")
    return client, org, owner, researcher, viewer


def load(client, account, org, content=FILE, mapping=None, label="Tool export", on=DAY):
    return client.post(
        f"{API}/imports",
        json={
            "filename": "products.csv",
            "content": content,
            "mapping": mapping or MAPPING,
            "source_label": label,
            "observed_on": on,
        },
        headers=account.headers(org),
    )


def products(client, account, org, **params):
    response = client.get(f"{API}/products", params=params, headers=account.headers(org))
    assert response.status_code == 200, response.text
    return response.json()


def asins(page):
    return [item["asin"] for item in page["items"]]


# --- reading a file ----------------------------------------------------------------------


def test_columns_are_matched_to_fields_by_their_headings():
    headers, data = csvfile.read(FILE)
    assert len(data) == 5
    suggested = csvfile.suggest(headers)
    assert suggested == {**MAPPING, "length_in": None, "width_in": None, "height_in": None}
    # A heading is used once, even when two fields could claim it.
    assert csvfile.suggest(["asin", "Sales"])["monthly_sales"] == "Sales"
    assert csvfile.suggest(["Rank", "Sales Rank"])["bsr"] == "Sales Rank"


@pytest.mark.parametrize(
    "key,raw,value",
    [
        ("price", " $1,234.565 ", Decimal("1234.57")),
        ("price", "19", Decimal("19.00")),
        ("rating", "4.5", Decimal("4.50")),
        ("review_count", "1,240", 1240),
        ("review_count", "85.0", 85),
        ("bsr", "#3,210", 3210),
        ("weight_lb", "0.6", Decimal("0.6000")),
        ("asin", " b0aaaaaaa3 ", "B0AAAAAAA3"),
        ("title", "  Two   spaces\tand a tab ", "Two spaces and a tab"),
        ("title", "=HYPERLINK(1)", "=HYPERLINK(1)"),
        ("price", "N/A", None),
        ("bsr", " - ", None),
        ("rating", "", None),
    ],
)
def test_a_cell_becomes_one_typed_value(key, raw, value):
    assert csvfile.parse_cell(csvfile.BY_KEY[key], raw) == value


@pytest.mark.parametrize(
    "key,raw,why",
    [
        ("price", "abc", "is not a number"),
        ("price", "-4", "is negative"),
        ("price", "1e400", "is too large"),
        ("price", "NaN ", None),
        ("price", "Infinity", "is not a number"),
        ("rating", "9", "is above 5"),
        ("review_count", "12.5", "is not a whole number"),
        ("bsr", "0", "is below 1"),
        ("asin", "NOTANASIN", "is not a 10-character ASIN"),
        ("asin", "B0AAAAAAA1X", "is not a 10-character ASIN"),
    ],
)
def test_a_cell_that_cannot_be_read_is_reported_not_guessed(key, raw, why):
    target = csvfile.BY_KEY[key]
    if why is None:
        assert csvfile.parse_cell(target, raw) is None  # "nan" means "not available"
        return
    with pytest.raises(ValueError, match=why):
        csvfile.parse_cell(target, raw)


@pytest.mark.parametrize(
    "content,message",
    [
        ("", "empty"),
        ("ASIN,Title\n", "no rows"),
        ("ASIN,ASIN\nB0AAAAAAA1,x\n", "own heading"),
        ("ASIN,\nB0AAAAAAA1,x\n", "own heading"),
        ("ASIN\x00,Title\nB0AAAAAAA1,x\n", "text file"),
        ("ASIN\n" + "B0AAAAAAA1\n" * (csvfile.MAX_ROWS + 1), "more than 5,000 rows"),
        (",".join(f"c{i}" for i in range(81)) + "\nB0AAAAAAA1\n", "more than 80 columns"),
    ],
)
def test_a_file_that_cannot_be_used_says_why(content, message):
    with pytest.raises(csvfile.FileProblem, match=message):
        csvfile.read(content)


def test_semicolon_and_tab_files_and_a_byte_order_mark_are_read():
    for delimiter in (";", "\t"):
        headers, data = csvfile.read(f"\ufeffASIN{delimiter}Price\nB0AAAAAAA1{delimiter}9.99\n")
        assert headers == ["ASIN", "Price"]
        assert data == [["B0AAAAAAA1", "9.99"]]


# --- importing ---------------------------------------------------------------------------


def test_preview_shows_columns_and_a_suggested_mapping_without_storing(team):
    client, org, _, researcher, viewer = team
    url = f"{API}/imports/preview"
    assert client.post(url, json={"content": FILE}, headers=viewer.headers(org)).status_code == 403
    response = client.post(url, json={"content": FILE}, headers=researcher.headers(org))
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["row_count"] == 5
    assert body["headers"][:3] == ["ASIN", "Product Name", "Brand"]
    assert body["suggested"]["price"] == "Price"
    assert body["sample"][0][0] == "B0AAAAAAA1"
    assert {"key": "asin", "label": "ASIN", "required": True} in body["targets"]
    assert products(client, researcher, org)["total"] == 0

    bad = client.post(url, json={"content": "ASIN\n"}, headers=researcher.headers(org))
    assert (bad.status_code, bad.json()["code"]) == (422, "invalid_file")


def test_an_import_creates_products_and_reports_every_problem(team):
    client, org, owner, researcher, viewer = team
    assert load(client, viewer, org).status_code == 403
    response = load(client, researcher, org)
    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["row_count"], body["created_count"], body["updated_count"]) == (5, 4, 0)
    assert body["skipped_count"] == 1
    assert body["problems"] == [
        {"line": 5, "message": "ASIN is not a 10-character ASIN"},
        {
            "line": 6,
            "message": "Price is not a number; Number of reviews is not a whole number; "
            "Star rating is above 5; Best Sellers Rank is below 1; "
            "Units sold a month (estimate) is negative; Revenue a month (estimate) is too large",
        },
    ]

    page = products(client, viewer, org, sort="asin", dir="asc")
    assert asins(page) == ["B0AAAAAAA1", "B0AAAAAAA2", "B0AAAAAAA3", "B0AAAAAAA4"]
    press, _, board, odd = page["items"]
    assert press["title"] == "Garlic Press Pro"
    assert (press["price"], press["rating"], press["review_count"]) == ("19.99", "4.5", 1240)
    assert (press["bsr"], press["monthly_sales"], press["monthly_revenue"]) == (
        3210,
        900,
        "17991.00",
    )
    assert (press["seller_count"], press["weight_lb"]) == (3, "0.6")
    assert press["revenue_per_review"] == "14.51"  # 17991 / 1240, a derived figure
    assert press["observed_on"] == DAY
    # Where each figure came from, and what kind of figure it is.
    assert press["figures"]["price"] == {
        "on": DAY,
        "source": "csv_import",
        "label": "Tool export",
        "data_class": "user_supplied",
    }
    assert press["figures"]["monthly_sales"]["data_class"] == "provider_estimate"
    # Missing stays missing: nothing is filled in for an empty cell.
    assert board["asin"] == "B0AAAAAAA3"
    assert (board["price"], board["review_count"], board["rating"], board["bsr"]) == (
        "34.00",
        None,
        None,
        None,
    )
    assert (board["brand"], board["revenue_per_review"]) == ("", None)
    assert set(board["figures"]) == {"price"}
    # A row whose figures were all unreadable is still listed, with only what was read.
    assert (odd["price"], odd["seller_count"], odd["category"]) == (None, 2, "Toys")

    listed = client.get(f"{API}/imports", headers=viewer.headers(org)).json()
    assert [record["filename"] for record in listed] == ["products.csv"]
    log = client.get(f"{API}/audit-log", headers=owner.headers(org)).json()
    entry = next(e for e in log if e["action"] == "catalog.imported")
    assert entry["details"] == {"rows": 5, "created": 4, "updated": 0}


def test_loading_the_same_file_again_changes_nothing(team):
    client, org, _, researcher, _ = team
    load(client, researcher, org)
    again = load(client, researcher, org).json()
    assert (again["created_count"], again["updated_count"]) == (0, 4)
    detail = client.get(f"{API}/products/B0AAAAAAA1", headers=researcher.headers(org)).json()
    assert len(detail["history"]) == 1


def test_the_newest_dated_figure_wins_whatever_order_files_are_loaded(team):
    client, org, _, researcher, _ = team
    last_week = (TODAY - timedelta(days=7)).isoformat()
    newer = "ASIN,Price,Reviews\nB0AAAAAAA1,21.99,1300\n"
    older = "ASIN,Price,BSR\nB0AAAAAAA1,17.99,5000\n"
    mapping = {"asin": "ASIN", "price": "Price", "review_count": "Reviews"}
    assert load(client, researcher, org, newer, mapping).status_code == 201
    old_mapping = {"asin": "ASIN", "price": "Price", "bsr": "BSR"}
    assert load(client, researcher, org, older, old_mapping, on=last_week).status_code == 201

    detail = client.get(f"{API}/products/B0AAAAAAA1", headers=researcher.headers(org)).json()
    product = detail["product"]
    # The older file did not overwrite the newer price, and still supplied the rank.
    assert (product["price"], product["review_count"], product["bsr"]) == ("21.99", 1300, 5000)
    assert product["figures"]["price"]["on"] == DAY
    assert product["figures"]["bsr"]["on"] == last_week
    assert product["observed_on"] == DAY
    assert [(s["observed_on"], s["price"]) for s in detail["history"]] == [
        (last_week, "17.99"),
        (DAY, "21.99"),
    ]


def test_a_repeated_asin_uses_the_later_line_and_says_so(team):
    client, org, _, researcher, _ = team
    content = "ASIN,Price\nB0AAAAAAA1,10\nB0AAAAAAA1,12\n"
    body = load(client, researcher, org, content, {"asin": "ASIN", "price": "Price"}).json()
    assert body["created_count"] == 1
    assert body["problems"] == [
        {"line": 2, "message": "Same ASIN as line 3; the later line was used"}
    ]
    assert products(client, researcher, org)["items"][0]["price"] == "12.00"


@pytest.mark.parametrize(
    "change,code",
    [
        ({"mapping": {"price": "Price"}}, "invalid_mapping"),
        ({"mapping": {"asin": "Nope"}}, "invalid_mapping"),
        ({"mapping": {"asin": "ASIN", "title": "ASIN"}}, "invalid_mapping"),
        ({"mapping": {"asin": "ASIN", "colour": "Price"}}, "invalid_mapping"),
        ({"mapping": {"asin": "Price"}}, "invalid_file"),
        ({"observed_on": (TODAY + timedelta(days=1)).isoformat()}, "invalid_request"),
        ({"content": "ASIN\n"}, "invalid_file"),
    ],
)
def test_an_import_that_cannot_run_stores_nothing(team, change, code):
    client, org, _, researcher, _ = team
    body = {
        "filename": "p.csv",
        "content": FILE,
        "mapping": MAPPING,
        "source_label": "Tool export",
        "observed_on": DAY,
        **change,
    }
    response = client.post(f"{API}/imports", json=body, headers=researcher.headers(org))
    assert (response.status_code, response.json()["code"]) == (422, code)
    assert products(client, researcher, org)["total"] == 0
    assert client.get(f"{API}/imports", headers=researcher.headers(org)).json() == []


def test_file_text_is_stored_as_text_and_never_interpreted(team):
    client, org, _, researcher, _ = team
    content = 'ASIN,Title\nB0AAAAAAA1,"<script>alert(1)</script> \'; drop table products; --"\n'
    assert (
        load(client, researcher, org, content, {"asin": "ASIN", "title": "Title"}).status_code
        == 201
    )
    page = products(client, researcher, org)
    assert page["items"][0]["title"] == "<script>alert(1)</script> '; drop table products; --"
    assert page["total"] == 1


# --- the explorer ------------------------------------------------------------------------


def test_filters_sort_and_paging(team):
    client, org, _, researcher, viewer = team
    load(client, researcher, org)

    assert asins(products(client, viewer, org, min_price="15", sort="price", dir="asc")) == [
        "B0AAAAAAA1",
        "B0AAAAAAA3",
    ]
    assert asins(products(client, viewer, org, max_price="15")) == ["B0AAAAAAA2"]
    # A product without the figure is left out of a filter on it.
    assert asins(products(client, viewer, org, max_reviews=5000, sort="reviews")) == [
        "B0AAAAAAA1",
        "B0AAAAAAA2",
    ]
    assert asins(products(client, viewer, org, min_rating="4.3")) == ["B0AAAAAAA1"]
    assert asins(products(client, viewer, org, max_bsr=10000)) == ["B0AAAAAAA1"]
    assert asins(products(client, viewer, org, min_sales=1000, min_revenue="20000")) == [
        "B0AAAAAAA2"
    ]
    assert asins(products(client, viewer, org, max_sellers=1)) == ["B0AAAAAAA2"]
    assert asins(products(client, viewer, org, category="Toys")) == ["B0AAAAAAA4"]
    assert asins(products(client, viewer, org, q="spatula")) == ["B0AAAAAAA2"]
    assert asins(products(client, viewer, org, q="zest")) == ["B0AAAAAAA1"]
    assert asins(products(client, viewer, org, q="b0aaaaaaa3")) == ["B0AAAAAAA3"]
    # A wildcard typed by a user is a plain character, not a pattern.
    assert asins(products(client, viewer, org, q="%")) == []

    # Unknown figures sort last in either direction.
    assert asins(products(client, viewer, org, sort="revenue_per_review", dir="desc")) == [
        "B0AAAAAAA2",
        "B0AAAAAAA1",
        "B0AAAAAAA3",
        "B0AAAAAAA4",
    ]
    assert asins(products(client, viewer, org, sort="bsr", dir="asc"))[:2] == [
        "B0AAAAAAA1",
        "B0AAAAAAA2",
    ]

    first = products(client, viewer, org, sort="asin", dir="asc", limit=3)
    rest = products(client, viewer, org, sort="asin", dir="asc", limit=3, offset=3)
    assert (first["total"], len(first["items"]), asins(rest)) == (4, 3, ["B0AAAAAAA4"])
    assert first["categories"] == ["Kitchen & Dining", "Toys"]


@pytest.mark.parametrize(
    "params",
    [
        {"sort": "password"},
        {"dir": "sideways"},
        {"limit": 1000},
        {"min_price": "-1"},
        {"min_rating": "6"},
        {"colour": "red"},
        {"watchlist": "not-a-uuid"},
    ],
)
def test_a_filter_that_makes_no_sense_is_refused(team, params):
    client, org, _, researcher, _ = team
    response = client.get(f"{API}/products", params=params, headers=researcher.headers(org))
    assert response.status_code == 422


# --- products and their history ----------------------------------------------------------


def test_a_product_can_be_added_changed_tracked_and_deleted_by_hand(team):
    client, org, owner, researcher, viewer = team
    url = f"{API}/products"
    new = {"asin": "B0BBBBBBB1", "title": "Herb Scissors", "weight_lb": "0.3"}
    assert client.post(url, json=new, headers=viewer.headers(org)).status_code == 403
    created = client.post(url, json=new, headers=researcher.headers(org))
    assert created.status_code == 201, created.text
    assert created.json()["history"] == []
    assert created.json()["product"]["price"] is None
    duplicate = client.post(url, json=new, headers=researcher.headers(org))
    assert (duplicate.status_code, duplicate.json()["code"]) == (409, "product_exists")
    for bad in (
        {"asin": "short"},
        {"asin": "b0bbbbbbb2"},
        {"asin": "B0BBBBBBB2", "weight_lb": 0.3},
    ):
        assert client.post(url, json=bad, headers=researcher.headers(org)).status_code == 422

    one = f"{url}/B0BBBBBBB1"
    patched = client.patch(
        one,
        json={"note": "Ask the supplier about steel grade", "length_in": "8", "weight_lb": None},
        headers=researcher.headers(org),
    ).json()["product"]
    assert (patched["note"], patched["length_in"], patched["weight_lb"]) == (
        "Ask the supplier about steel grade",
        "8",
        None,
    )
    assert patched["title"] == "Herb Scissors"

    yesterday = (TODAY - timedelta(days=1)).isoformat()
    snapshots = f"{one}/snapshots"
    first = {"observed_on": yesterday, "price": "14.99", "review_count": 210, "bsr": 8800}
    assert client.post(snapshots, json=first, headers=viewer.headers(org)).status_code == 403
    assert client.post(snapshots, json=first, headers=researcher.headers(org)).status_code == 201
    second = {"observed_on": DAY, "price": "13.49", "review_count": 236}
    detail = client.post(snapshots, json=second, headers=researcher.headers(org)).json()
    product = detail["product"]
    assert (product["price"], product["review_count"], product["bsr"]) == ("13.49", 236, 8800)
    assert product["figures"]["bsr"]["on"] == yesterday
    assert product["figures"]["price"]["label"] == "Entered by hand"
    assert [s["price"] for s in detail["history"]] == ["14.99", "13.49"]
    # Correcting today's entry replaces it instead of adding a second one.
    fixed = client.post(
        snapshots, json={"observed_on": DAY, "price": "13.99"}, headers=researcher.headers(org)
    ).json()
    assert [s["price"] for s in fixed["history"]] == ["14.99", "13.99"]
    assert fixed["product"]["review_count"] == 210  # the corrected entry no longer gives one

    for bad in (
        {"observed_on": DAY},
        {"observed_on": (TODAY + timedelta(days=2)).isoformat(), "price": "1"},
        {"observed_on": DAY, "price": 13.99},
        {"observed_on": DAY, "rating": "5.1"},
        {"observed_on": DAY, "bsr": 0},
        {"observed_on": DAY, "price": "1.999"},
    ):
        assert client.post(snapshots, json=bad, headers=researcher.headers(org)).status_code == 422

    assert client.get(f"{url}/b0bbbbbbb1", headers=viewer.headers(org)).status_code == 200
    assert client.get(f"{url}/B0ZZZZZZZZ", headers=viewer.headers(org)).status_code == 404
    assert client.delete(one, headers=viewer.headers(org)).status_code == 403
    assert client.delete(one, headers=researcher.headers(org)).status_code == 204
    assert client.get(one, headers=viewer.headers(org)).status_code == 404
    log = client.get(f"{API}/audit-log", headers=owner.headers(org)).json()
    assert {"catalog.product_added", "catalog.product_deleted"} <= {e["action"] for e in log}


def test_revenue_per_review_is_exact_and_absent_without_both_figures():
    assert service.revenue_per_review(Decimal("17991.00"), 1240) == Decimal("14.51")
    assert service.revenue_per_review(Decimal("100.00"), 3) == Decimal("33.33")
    assert service.revenue_per_review(Decimal("100.00"), 0) is None
    assert service.revenue_per_review(None, 10) is None
    assert service.revenue_per_review(Decimal("5.00"), None) is None


# --- watchlists --------------------------------------------------------------------------


def test_watchlists_hold_products_and_filter_the_explorer(team):
    client, org, _, researcher, viewer = team
    load(client, researcher, org)
    url = f"{API}/watchlists"
    assert (
        client.post(url, json={"name": "Shortlist"}, headers=viewer.headers(org)).status_code == 403
    )
    created = client.post(url, json={"name": "  Shortlist "}, headers=researcher.headers(org))
    assert created.status_code == 201, created.text
    shortlist = created.json()
    assert (shortlist["name"], shortlist["count"]) == ("Shortlist", 0)
    taken = client.post(url, json={"name": "Shortlist"}, headers=researcher.headers(org))
    assert (taken.status_code, taken.json()["code"]) == (409, "name_taken")
    other = client.post(url, json={"name": "Later"}, headers=researcher.headers(org)).json()

    item = f"{url}/{shortlist['id']}/items"
    for asin in ("B0AAAAAAA1", "B0AAAAAAA2", "B0AAAAAAA1"):
        response = client.put(f"{item}/{asin}", headers=researcher.headers(org))
        assert response.status_code == 200, response.text
    assert response.json()["count"] == 2
    assert client.put(f"{item}/B0ZZZZZZZZ", headers=researcher.headers(org)).status_code == 404
    assert client.put(f"{item}/B0AAAAAAA3", headers=viewer.headers(org)).status_code == 403

    page = products(client, viewer, org, watchlist=shortlist["id"], sort="asin", dir="asc")
    assert asins(page) == ["B0AAAAAAA1", "B0AAAAAAA2"]
    assert page["items"][0]["watchlists"] == [shortlist["id"]]
    assert products(client, viewer, org, watchlist=other["id"])["total"] == 0
    assert [
        (w["name"], w["count"]) for w in client.get(url, headers=viewer.headers(org)).json()
    ] == [
        ("Later", 0),
        ("Shortlist", 2),
    ]

    removed = client.delete(f"{item}/B0AAAAAAA1", headers=researcher.headers(org))
    assert removed.json()["count"] == 1
    renamed = client.patch(
        f"{url}/{other['id']}", json={"name": "Shortlist"}, headers=researcher.headers(org)
    )
    assert (renamed.status_code, renamed.json()["code"]) == (409, "name_taken")
    renamed = client.patch(
        f"{url}/{other['id']}", json={"name": "Maybe"}, headers=researcher.headers(org)
    )
    assert renamed.json()["name"] == "Maybe"

    # Deleting a product takes it off its lists; deleting a list keeps its products.
    client.delete(f"{API}/products/B0AAAAAAA2", headers=researcher.headers(org))
    assert products(client, viewer, org, watchlist=shortlist["id"])["total"] == 0
    assert (
        client.delete(f"{url}/{shortlist['id']}", headers=researcher.headers(org)).status_code
        == 204
    )
    assert products(client, viewer, org)["total"] == 3


# --- isolation ---------------------------------------------------------------------------


def test_one_workspace_never_sees_or_touches_anothers_catalog(client, register):
    alice, bob = register("alice@example.com"), register("bob@example.com")
    org_a, org_b = alice.create_org("A"), bob.create_org("B")
    load(client, alice, org_a)
    watchlist = client.post(
        f"{API}/watchlists", json={"name": "Mine"}, headers=alice.headers(org_a)
    ).json()

    assert products(client, bob, org_b)["total"] == 0
    assert client.get(f"{API}/products/B0AAAAAAA1", headers=bob.headers(org_b)).status_code == 404
    # The same ASIN in another workspace is a separate product.
    content = "ASIN,Price\nB0AAAAAAA1,99\n"
    assert load(client, bob, org_b, content, {"asin": "ASIN", "price": "Price"}).status_code == 201
    mine = client.get(f"{API}/products/B0AAAAAAA1", headers=alice.headers(org_a)).json()
    assert mine["product"]["price"] == "19.99"
    # Bob cannot put his product on Alice's list, nor see it.
    put = client.put(
        f"{API}/watchlists/{watchlist['id']}/items/B0AAAAAAA1", headers=bob.headers(org_b)
    )
    assert put.status_code == 404
    assert products(client, bob, org_b, watchlist=watchlist["id"])["total"] == 0


def test_the_database_refuses_a_child_row_that_points_into_another_workspace(client, register):
    alice, bob = register("alice@example.com"), register("bob@example.com")
    org_a, org_b = alice.create_org("A"), bob.create_org("B")
    load(client, alice, org_a)
    engine = create_engine(APP_URL)
    with engine.connect() as conn:
        conn.execute(text("select set_config('app.org_id', :v, false)"), {"v": org_a})
        product_id = conn.execute(text("select id from products limit 1")).scalar_one()
        conn.execute(text("select set_config('app.org_id', :v, false)"), {"v": org_b})
        with pytest.raises(DBAPIError, match="foreign key"):
            conn.execute(
                text(
                    "insert into product_snapshots (org_id, product_id, source, source_label,"
                    " observed_on, price, created_by) values (:o, :p, 'manual', 'x', :d, 1, :u)"
                ),
                {"o": org_b, "p": product_id, "d": date(2026, 1, 1), "u": bob.user_id()},
            )
    engine.dispose()


def test_an_import_record_cannot_be_rewritten_by_the_application(team):
    client, org, _, researcher, _ = team
    load(client, researcher, org)
    engine = create_engine(APP_URL)
    with engine.connect() as conn:
        conn.execute(text("select set_config('app.org_id', :v, false)"), {"v": org})
        assert conn.execute(text("select count(*) from product_imports")).scalar_one() == 1
        with pytest.raises(DBAPIError, match="permission denied"):
            conn.execute(text("update product_imports set row_count = 0"))
    engine.dispose()
