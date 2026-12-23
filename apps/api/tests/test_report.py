"""A run's report: its shape, its limits, and a spreadsheet file that cannot run a formula."""

import csv
import io
import re

import pytest

from huntscout.modules.research import report

from .test_opportunities import (
    COUNTS,
    KITCHEN,
    NOW,
    add_tables,
    finished,
    load,
    market,  # noqa: F401
    team,  # noqa: F401
)
from .test_research import API, drive, mission, start

ITEM_KEYS = {
    "id",
    "rank",
    "asin",
    "title",
    "brand",
    "category",
    "status",
    "score",
    "score_low",
    "score_high",
    "confidence",
    "band",
    "verdict",
    "price",
    "monthly_units",
    "ceiling",
    "binding",
    "headroom",
    "unit_profit",
    "first_order_cost",
    "findings",
    "rules",
    "doubts",
    "unknown",
    "reason",
}


def read(client, account, org, run_id, suffix=""):
    return client.get(f"{API}/runs/{run_id}/report{suffix}", headers=account.headers(org))


def test_a_finished_run_has_a_report_with_its_results_and_its_limits(market):  # noqa: F811
    client, org, _, researcher, viewer = market
    run = finished(client, researcher, org)
    response = read(client, viewer, org, run["id"])
    assert response.status_code == 200, response.text
    found = response.json()

    # The shape other programs may rely on.
    assert set(found) == {
        "schema_version",
        "generated_at",
        "mission",
        "run",
        "constraints",
        "plan",
        "profile",
        "counts",
        "notes",
        "failures",
        "ranked",
        "not_ranked",
        "limits",
    }
    assert found["schema_version"] == 1
    assert found["mission"] == {
        "id": run["mission_id"],
        "name": "Kitchen under 15k",
        "depth": "quick",
    }
    assert found["run"] == {
        "id": run["id"],
        "attempt": 1,
        "status": "completed",
        "summary": "7 products fit your constraints. 5 of them are ranked.",
        "started_at": run["started_at"],
        "finished_at": run["finished_at"],
    }
    assert found["constraints"] == run["constraints"]
    assert found["plan"]["defaults"] == ["ads_share", "first_order_units", "return_rate"]
    assert found["profile"] == {"version": "v1-uncalibrated", "calibrated": False}
    assert found["counts"] == COUNTS
    assert found["notes"] == run["result"]["notes"] and found["failures"] == []

    assert [item["rank"] for item in found["ranked"]] == [1, 2, 3, 4, 5]
    assert all(set(item) == ITEM_KEYS for item in found["ranked"] + found["not_ranked"])
    first = found["ranked"][0]
    assert (first["asin"], first["title"], first["status"]) == (
        "B0OPP00001",
        "Garlic Press",
        "ranked",
    )
    assert (first["ceiling"], first["binding"], first["headroom"]) == ("8.81", "margin", "0.3525")
    assert (first["unit_profit"], first["first_order_cost"]) == ("4.51", "4405.00")
    assert (first["verdict"], first["reason"]) == ("holds", None)
    assert first["unknown"] == ["Sourcing feasibility"]
    assert first["rules"] == ["Things that touch food"]
    assert (
        'Its name contains "garlic press". Things that touch food are within what FDA '
        "regulates; the page read does not say what a seller must do (U.S. Food and Drug "
        "Administration)."
    ) in first["findings"]
    assert first["findings"][0].startswith("About 900 units a month, by the estimate of")
    assert all(isinstance(text, str) and text for text in first["findings"])
    assert first["doubts"][0] == {
        "severity": "caution",
        "text": (
            "The fees come from tables that have not been confirmed against Amazon's own "
            "pages. Confirm them under Reference data."
        ),
    }

    assert [(item["asin"], item["status"]) for item in found["not_ranked"]] == [
        ("B0OPP00006", "insufficient_evidence"),
        ("B0OPP00007", "excluded"),
    ]
    pot = found["not_ranked"][1]
    assert pot["rank"] is None and pot["reason"].startswith("At $18.00, Amazon's fees")
    # Fees used up the price: there is no cost limit to report.
    assert (pot["ceiling"], pot["binding"], pot["unit_profit"]) == (None, None, None)

    # A report says what it is not, every time.
    assert len(found["limits"]) == 7
    assert found["limits"][3].startswith("Product rules are checked by comparing words")
    assert found["limits"][4].startswith("The rule check has nothing on: batteries, mains")
    assert found["limits"][1] == (
        "The highest landed cost is a limit worked out from the price, the fees and the "
        "plan. It is not a quote: no supplier has been asked."
    )
    assert found["limits"][-1].startswith("Scores use the profile v1-uncalibrated.")


def test_a_report_waits_for_a_run_that_finished_with_results(market):  # noqa: F811
    client, org, _, researcher, viewer = market
    _, run_id = start(client, researcher, org)
    for suffix in ("", "/csv"):
        early = read(client, viewer, org, run_id, suffix)
        assert (early.status_code, early.json()["code"]) == (409, "report_not_ready")
        assert client.get(f"{API}/runs/{run_id}/report{suffix}").status_code == 401
        missing = read(client, viewer, org, "00000000-0000-0000-0000-000000000000", suffix)
        assert missing.status_code == 404
    cancelled = client.post(f"{API}/runs/{run_id}/cancel", headers=researcher.headers(org))
    assert cancelled.json()["status"] == "cancelled"
    assert read(client, viewer, org, run_id).status_code == 409
    _, again = start(client, researcher, org, mission(name="Again"))
    drive()
    assert read(client, viewer, org, again).status_code == 200


def test_a_run_with_nothing_to_score_still_has_a_report(team):  # noqa: F811
    client, org, owner, researcher, viewer = team
    add_tables(client, owner, org)
    load(client, researcher, org, NOW)
    nothing = mission(constraints={"price_min": "500", "price_max": "600"})
    run = finished(client, researcher, org, nothing)
    found = read(client, viewer, org, run["id"]).json()
    assert found["ranked"] == [] and found["not_ranked"] == []
    assert (found["plan"], found["profile"]) == (None, None)
    assert found["counts"] == dict.fromkeys(COUNTS, 0)
    assert found["run"]["summary"] == "No product in your catalog fits these constraints."
    assert len(found["limits"]) == 5
    file = read(client, viewer, org, run["id"], "/csv")
    assert file.status_code == 200
    assert list(csv.reader(io.StringIO(file.text.lstrip("\ufeff")))) == [list(report.COLUMNS)]


def test_the_spreadsheet_file_has_one_row_a_product_and_never_a_formula(team):  # noqa: F811
    client, org, owner, researcher, viewer = team
    add_tables(client, owner, org)
    hostile = (
        f'B0OPP00010,"=HYPERLINK(""http://evil.example"",""Click"")",+cmd,{KITCHEN},'
        "25.00,4.0,100,9000,400,10000.00,1,0.8,8,3,2\n"
        f"B0OPP00011,@SUM(A1:A9),-2+3,{KITCHEN},26.00,4.0,100,9000,400,10400.00,1,0.8,8,3,2\n"
    )
    load(client, researcher, org, NOW + hostile)
    run = finished(client, researcher, org)

    response = read(client, viewer, org, run["id"], "/csv")
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["cache-control"] == "no-store"
    assert re.fullmatch(
        r'attachment; filename="hunt-scout-report-\d{4}-\d\d-\d\d-[0-9a-f]{8}\.csv"',
        response.headers["content-disposition"],
    )
    assert response.text.startswith("\ufeff")
    rows = list(csv.reader(io.StringIO(response.text.lstrip("\ufeff"))))
    assert rows[0] == list(report.COLUMNS)
    assert len(rows) == 1 + 9
    assert all(len(row) == len(report.COLUMNS) for row in rows)
    by_asin = {row[2]: dict(zip(report.COLUMNS, row, strict=True)) for row in rows[1:]}

    # Text from outside that a spreadsheet would run is written as text.
    assert by_asin["B0OPP00010"]["Title"] == '\'=HYPERLINK("http://evil.example","Click")'
    assert by_asin["B0OPP00010"]["Brand"] == "'+cmd"
    assert by_asin["B0OPP00011"]["Title"] == "'@SUM(A1:A9)"
    assert by_asin["B0OPP00011"]["Brand"] == "'-2+3"
    assert not any(cell.startswith(("=", "+", "-", "@")) for row in rows for cell in row)

    press = by_asin["B0OPP00001"]
    assert press["Status"] == "Ranked" and press["Rank"].isdigit()
    assert (press["Title"], press["Brand"], press["Category"]) == (
        "Garlic Press",
        "Alpha",
        "Kitchen & Dining",
    )
    assert (press["Price"], press["Units a month (estimate)"]) == ("24.99", "900")
    assert (press["Highest landed cost"], press["Limit set by"]) == ("8.81", "margin")
    assert press["Profit a unit at that cost"] == "4.51"
    assert press["Cost of a first order"] == "4405.00"
    assert press["Evidence"] == "Holds up"
    # One reading each: no history, so stability is not scored either.
    assert press["Not scored for lack of evidence"] == "Sourcing feasibility; Stability"
    assert press["Rules that may apply"] == "Things that touch food"
    assert press["Why it is not ranked"] == "" and int(press["Doubts"]) > 0

    # A result that is not ranked shows no score that could be mistaken for a rank.
    infuser = by_asin["B0OPP00006"]
    assert infuser["Status"] == "Needs more evidence"
    assert (infuser["Rank"], infuser["Score"], infuser["Confidence"]) == ("", "", "")
    assert infuser["Why it is not ranked"].startswith("Not enough is known about demand")
    assert by_asin["B0OPP00007"]["Status"] == "Left out"

    # The same holds for the report as data: nothing was altered on the way in.
    document = read(client, viewer, org, run["id"]).json()
    titles = {item["asin"]: item["title"] for item in document["ranked"]}
    assert titles["B0OPP00010"] == '=HYPERLINK("http://evil.example","Click")'


@pytest.mark.parametrize(
    "value,expected",
    [
        ("=1+1", "'=1+1"),
        ("+1", "'+1"),
        ("-1", "'-1"),
        ("@cmd", "'@cmd"),
        ("\t=1", "'\t=1"),
        ("\r=1", "'\r=1"),
        ("Garlic Press", "Garlic Press"),
        ("a=b", "a=b"),
        ("", ""),
        (None, ""),
        (12, "12"),
        ("8.81", "8.81"),
    ],
)
def test_a_cell_that_starts_like_a_formula_is_made_literal(value, expected):
    assert report.safe_cell(value) == expected


def test_a_catalog_with_one_reading_each_still_gives_a_complete_report(team):  # noqa: F811
    client, org, owner, researcher, viewer = team
    add_tables(client, owner, org)
    load(client, researcher, org, NOW)
    run = finished(client, researcher, org)
    found = read(client, viewer, org, run["id"]).json()
    assert found["counts"] == COUNTS
    assert "Stability" in found["ranked"][0]["unknown"]
