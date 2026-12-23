"""Recalls in a mission: the words searched, the count that comes back and what it does.

The words are worked out from a product's name by rule. These tests pin the names that
were thought about, so that a change to the rule shows up as a change in a test.
"""

import json
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest

from huntscout.modules.providers import http
from huntscout.modules.research import kind
from huntscout.modules.research import steps as work

from .test_compliance import LAMP, PRESS, STAND, TOWEL, shelf  # noqa: F401
from .test_opportunities import (
    by_asin,
    doubts,
    levers,
    metric,
    opportunities,
    opportunity,
    team,  # noqa: F401
)
from .test_research import API, clock, drive, mission, run_of, start  # noqa: F401

# --- the words ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "title,brand,expected",
    [
        ("OXO Good Grips Soft-Handled Garlic Press, Black", "OXO", "garlic press"),
        ("Zulay Kitchen Premium Garlic Press Set - Rust Proof", "Zulay Kitchen", "garlic press"),
        ("Garlic Press w/ Peeler", "", "garlic press"),
        ("Phone Stand for Desk", "", "phone stand"),
        ("Kids Lunch Box", "Alpha", "lunch box"),
        ("Lunch Boxes (2 Pack)", "", "lunch box"),
        ("Silicone Baking Mat Set", "", "baking mat"),
        ("Bamboo Drawer Organizer", "", "drawer organizer"),
        ("Antibacterial Cutting Board", "", "cutting board"),
        ("Cotton Bath Towel", "", "bath towel"),
        ("Batteries | AA, 24 count", "", "battery"),
        # One word is enough when it is all that names the thing.
        ("Rechargeable Lamp", "", "lamp"),
        ("Stainless Steel Tongs", "", "tong"),
        # The brand is dropped only where it leads the name.
        ("Press by Alpha", "Alpha", "press alpha"),
    ],
)
def test_the_words_searched_are_the_name_of_the_thing(title, brand, expected):
    assert kind.words_for(title, brand) == expected


@pytest.mark.parametrize("title", ["", "   ", "12 Pack", "Stainless Steel", "Glass", "XL", "Go"])
def test_a_name_that_names_nothing_gives_no_words(title):
    assert kind.words_for(title) is None


def test_the_rule_is_a_guess_and_these_are_names_it_gets_wrong():
    # Kept as a record: the rule has no way to know that "pre-seasoned" describes.
    assert kind.words_for("Lodge 10.25 Inch Cast Iron Pre-Seasoned Skillet", "Lodge") == (
        "seasoned skillet"
    )


def test_the_words_are_plain_and_two_at_most():
    for title in ("A  Very   LONG Name Of Many Words Indeed!!", "Café Crème Spoon", "T-Shirts"):
        words = kind.words_for(title)
        assert words is not None
        assert words == words.lower() and len(words.split()) <= kind.WORDS
        assert all(part.isalpha() and part.isascii() for part in words.split())


def test_one_recall_is_written_in_the_singular():
    from decimal import Decimal

    from huntscout.modules.research import analysis

    from .test_opportunities import product

    count = analysis.RecallCount(
        words="garlic press",
        since=date(2021, 12, 24),
        count=1,
        capped=False,
        retrieved_on=date(2026, 12, 24),
        source="US product recalls (CPSC)",
        url="https://www.cpsc.gov/Recalls",
    )
    setting = work.setting_of(
        work.Constraints(capital_usd=Decimal("15000"), target_margin_after_ads=Decimal("0.18")),
        date(2026, 12, 24),
        {"garlic press": count},
    )
    worked = analysis._Work(setting)
    stored = analysis._recalls(worked, product("B0RCL00001", title="Garlic Press"))
    assert stored is not None and stored["count"] == 1
    assert worked.shown["recalls"] == "1 recall"
    assert worked.findings[0].text == (
        "The U.S. Consumer Product Safety Commission has published 1 recall that names "
        '"garlic press", dated 2021-12-24 or later. It is of particular products, not of this '
        "one, and shows what has gone wrong with things of this kind."
    )


def test_five_years_back_from_a_leap_day_is_the_day_before():
    assert work.years_back(date(2028, 2, 29), 5) == date(2023, 2, 28)
    assert work.years_back(date(2026, 12, 24), 5) == date(2021, 12, 24)


@pytest.mark.parametrize(
    "words,text,expected",
    [
        ("tong", "Kitchen Tongs, 12 inch", True),
        ("tong", "LATTJO Tongue drums", False),
        ("lamp", "Table Lamps", True),
        ("lamp", "C-clamps | Bar clamp", False),
        ("lunch box", "Relic Lunch Boxes (Cups only)", True),
        ("battery", "AA Batteries", True),
        ("garlic press", "IKEA 365+ garlic presses", True),
        ("garlic press", "Garlic-Press", True),
        ("garlic press", "Garlic pressing machine", False),
        ("", "Anything", False),
    ],
)
def test_a_recall_counts_only_when_it_names_the_thing_as_whole_words(words, text, expected):
    assert kind.named_in(words, text) is expected


# --- a mission ---------------------------------------------------------------------------------

TODAY = datetime.now(UTC).date()
SINCE = work.years_back(TODAY, work.RECALL_YEARS).isoformat()


def recall(number, days_ago, name, title="A recall", url=None):
    when = None if days_ago is None else (TODAY - timedelta(days=days_ago)).isoformat()
    return {
        "RecallNumber": str(number),
        "RecallDate": None if when is None else f"{when}T00:00:00",
        "Title": title,
        "URL": url or f"https://www.cpsc.gov/Recalls/{number}",
        "Products": [{"Name": name}],
    }


FOUND = {
    # Two in the five years, one older, one without a date, and one the source returns for
    # holding the letters, which names something else.
    "garlic press": [
        recall(
            1, 30, "Garlic Presses", "Newest <script>alert(1)</script>", "https://evil.example/x"
        ),
        recall(2, 400, "Steel garlic press", "Older but counted"),
        recall(3, 6 * 366, "Garlic press", "Too old to count"),
        recall(4, None, "Garlic press", "No date"),
        recall(5, 10, "Garlic pressing machines", "Something else"),
    ],
    # More than the source lists, every one of them recent.
    "bath towel": [recall(100 + n, n + 1, "Bath towels") for n in range(60)],
    # The source finds "lamp" inside "clamp" as well.
    "lamp": [recall(10 + n, 50 * (n + 1), "Table lamps") for n in range(6)]
    + [recall(20 + n, 5, "C-clamps") for n in range(3)],
}


class Recalls:
    """Stands in for the commission's web service and records the words it was asked for."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.status: int | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        assert request.url.host == "www.saferproducts.gov", request.url
        words = request.url.params["ProductName"]
        self.asked.append(words)
        if self.status is not None:
            return httpx.Response(self.status, text="<html>secret internal error</html>")
        return httpx.Response(200, json=FOUND.get(words, []))


@pytest.fixture
def recalls(offline):
    stand_in = Recalls()
    http.transport = httpx.MockTransport(stand_in)
    return stand_in


def check_source(client, owner, org):
    checked = client.post(f"{API}/providers/cpsc_recalls/test", headers=owner.headers(org))
    assert checked.status_code == 200 and checked.json()["ok"] is True, checked.text


STANDARD = mission(depth="standard")
KINDS = [
    "bath towel",
    "cutting board",
    "garlic press",
    "lamp",
    "phone stand",
    "toy ball",
    "water bottle",
]
NOT_CHECKED = (
    "Recalls are not looked up: the recalls source has not answered a check in this workspace "
    "yet. Check it under Data sources, then start a mission again."
)


def searches(run, status="succeeded"):
    """The words of the run's recall searches that ended this way, from their titles."""
    return [
        step["title"].removeprefix('Search recalls for "').removesuffix('"')
        for step in run["steps"]
        if step["kind"] == "recall_search" and step["status"] == status
    ]


def read(client, account, org, run, asin):
    items = by_asin(opportunities(client, account, org, run["id"]))
    return opportunity(client, account, org, items[asin]["id"])


def test_recalls_are_not_looked_up_until_the_source_has_answered_a_check(shelf, recalls):  # noqa: F811
    client, org, _, researcher, viewer = shelf
    estimate = client.post(
        f"{API}/missions/estimate", json=STANDARD, headers=researcher.headers(org)
    ).json()
    assert NOT_CHECKED in estimate["notes"]
    assert "Recalls" not in [stage["title"] for stage in estimate["stages"]]
    assert estimate["provider_calls"] == {"low": 0, "high": 0}

    _, run_id = start(client, researcher, org, STANDARD)
    drive()
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "completed"
    assert NOT_CHECKED in run["result"]["notes"]
    assert searches(run) == [] and recalls.asked == []
    assert run["result"]["counts"]["recall_searches"] == 0

    press = read(client, viewer, org, run, PRESS)
    assert metric(press, "recalls") is None
    assert press["detail"]["recalls"] is None
    assert 'Recalls of products named "garlic press" were not looked up in this run.' in levers(
        press
    )


def test_a_quick_mission_makes_no_calls_and_does_not_mention_recalls(shelf, recalls):  # noqa: F811
    client, org, owner, researcher, _ = shelf
    check_source(client, owner, org)
    asked = len(recalls.asked)
    _, run_id = start(client, researcher, org)
    drive()
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "completed"
    assert searches(run) == [] and len(recalls.asked) == asked
    assert not any("ecalls" in note for note in run["result"]["notes"])


def test_a_mission_counts_the_recalls_of_each_kind_of_product_that_fits(shelf, recalls):  # noqa: F811
    client, org, owner, researcher, viewer = shelf
    check_source(client, owner, org)
    assert recalls.asked == ["garlic press"]  # the check itself

    estimate = client.post(
        f"{API}/missions/estimate", json=STANDARD, headers=researcher.headers(org)
    ).json()
    assert NOT_CHECKED not in estimate["notes"]
    assert {
        "title": "Recalls",
        "detail": "Search the published recalls for 7 kinds of product.",
    } in estimate["stages"]
    assert estimate["provider_calls"] == {"low": 0, "high": 7}

    _, run_id = start(client, researcher, org, STANDARD)
    drive()
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "completed", run["status_reason"]
    # One search for each kind, in the order of the plan, and one call each.
    assert searches(run) == KINDS
    assert recalls.asked[1:] == KINDS
    assert run["spent"]["provider_calls"] == 7
    assert run["result"]["counts"]["recall_searches"] == 7
    stages = [step["stage"] for step in run["steps"]]
    assert stages.index("recalls") < stages.index("analyse")
    step = next(s for s in run["steps"] if s["kind"] == "recall_search")
    assert step["title"] == 'Search recalls for "bath towel"'
    assert step["output"]["summary"] == (
        f'"bath towel": at least 50 recalls dated {SINCE} or later.'
    )
    # The source returns what holds the letters; only what names the thing is counted.
    lamps = next(s for s in run["steps"] if s["title"] == 'Search recalls for "lamp"')
    assert [(fact["label"], fact["value"]) for fact in lamps["output"]["facts"]] == [
        ("Returned by the source", "9"),
        ("Naming the thing as whole words", "6"),
        (f"Dated {SINCE} or later", "6"),
    ]

    # Two of the four count: one is too old and one has no date.
    press = read(client, viewer, org, run, PRESS)
    found = metric(press, "recalls")
    assert (found["value"], found["shown"], found["points"]) == ("2", "2 recalls", "75.0")
    assert (found["data_class"], found["age_days"], found["sources"]) == (
        "platform_estimate",
        0,
        1,
    )
    assert found["evidence"] == ["recalls.count", "recalls.words"]
    stored = press["detail"]["recalls"]
    assert (stored["words"], stored["since"], stored["count"], stored["capped"]) == (
        "garlic press",
        SINCE,
        2,
        False,
    )
    assert stored["retrieved_on"] == TODAY.isoformat()
    assert stored["url"] == "https://www.cpsc.gov/Recalls"
    # What the commission wrote is kept as text, and a link elsewhere is dropped.
    assert [(item["number"], item["title"], item["url"]) for item in stored["latest"]] == [
        ("1", "Newest <script>alert(1)</script>", None),
        ("2", "Older but counted", "https://www.cpsc.gov/Recalls/2"),
    ]
    said = {finding["key"]: finding for finding in press["detail"]["findings"]}
    assert said["recalls_found"]["text"] == (
        "The U.S. Consumer Product Safety Commission has published 2 recalls that name "
        f'"garlic press", dated {SINCE} or later. They are of particular products, not of this '
        "one, and show what has gone wrong with things of this kind."
    )
    assert said["recalls_found"]["evidence"] == ["recalls.count", "recalls.words"]
    doubt = doubts(press)["recalls_found"]
    assert doubt["severity"] == "note" and doubt["evidence"] == ["recalls.count"]
    assert doubt["text"] == (
        f'2 recalls of products named "garlic press" since {SINCE}. Read what went wrong in '
        "them before settling on a design or a supplier."
    )
    assert "Check the words that were searched for recalls." in levers(press)
    assert "were not looked up" not in levers(press)

    # The evidence says where the count came from and how the words were chosen.
    items = by_asin(opportunities(client, viewer, org, run["id"]))
    evidence = client.get(
        f"{API}/opportunities/{items[PRESS]['id']}/evidence", headers=viewer.headers(org)
    ).json()
    facts = {fact["key"]: fact for fact in evidence}
    count, words = facts["recalls.count"], facts["recalls.words"]
    assert (count["value"], count["kind"], count["data_class"]) == (
        "2 recalls",
        "lookup",
        "observed",
    )
    assert count["source"] == "US product recalls (CPSC)"
    assert count["observed_on"] == TODAY.isoformat()
    assert count["inputs"] == ["recalls.words"]
    assert (words["value"], words["kind"], words["data_class"]) == (
        "garlic press",
        "calculation",
        "platform_estimate",
    )
    assert words["method"] == kind.METHOD

    # The source lists its newest fifty: when all are recent, the count is a floor.
    towel = read(client, viewer, org, run, TOWEL)
    found = metric(towel, "recalls")
    assert (found["value"], found["shown"], found["points"]) == (
        "50",
        "At least 50 recalls",
        "0.0",
    )
    assert towel["detail"]["recalls"]["capped"] is True
    doubt = doubts(towel)["recalls_found"]
    assert doubt["severity"] == "caution"
    assert doubt["text"].startswith("At least 50 recalls of products")

    # A search that finds nothing scores well and is not called a safety record.
    stand = read(client, viewer, org, run, STAND)
    found = metric(stand, "recalls")
    assert (found["value"], found["shown"], found["points"]) == ("0", "None found", "100.0")
    said = {finding["key"]: finding for finding in stand["detail"]["findings"]}
    assert said["recalls_none"]["text"] == (
        "A search of the recalls published by the U.S. Consumer Product Safety Commission for "
        f'"phone stand" found none dated {SINCE} or later. The words were worked out from the '
        "product's name, and other words for the same thing may find some."
    )
    doubt = doubts(stand)["recalls_words"]
    assert doubt["severity"] == "note"
    assert doubt["text"] == (
        'No recall was found for "phone stand". Those words were worked out from the name by '
        "rule, so this is a search that found nothing, not a safety record."
    )

    # No rule covers the lamp, so its compliance part stays unknown: the recalls are shown
    # and argued from, and are not scored. Six is enough to be a caution.
    lamp = read(client, viewer, org, run, LAMP)
    assert metric(lamp, "recalls") is None
    assert (lamp["detail"]["recalls"]["count"], lamp["detail"]["recalls"]["capped"]) == (6, False)
    assert doubts(lamp)["recalls_found"]["severity"] == "caution"

    # A second mission the same day asks the source nothing: the answers are kept.
    asked = len(recalls.asked)
    _, second_id = start(client, researcher, org, STANDARD | {"name": "Again"})
    drive()
    second = run_of(client, researcher, org, second_id)
    assert second["status"] == "completed"
    assert searches(second) == KINDS
    assert len(recalls.asked) == asked and second["spent"]["provider_calls"] == 0
    assert metric(read(client, viewer, org, second, PRESS), "recalls")["shown"] == "2 recalls"


def test_a_limit_on_calls_is_a_limit_on_the_searches(shelf, recalls):  # noqa: F811
    client, org, owner, researcher, viewer = shelf
    check_source(client, owner, org)
    body = STANDARD | {"limits": {"provider_calls": 2}}
    _, run_id = start(client, researcher, org, body)
    drive()
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "completed"
    assert searches(run) == KINDS[:2] and run["spent"]["provider_calls"] == 2
    # The kinds that were not reached say so, and score nothing for recalls.
    press = read(client, viewer, org, run, PRESS)
    assert metric(press, "recalls") is None
    assert "were not looked up in this run" in levers(press)


def test_a_source_that_fails_leaves_a_gap_and_not_a_failed_run(shelf, recalls, clock):  # noqa: F811
    client, org, owner, researcher, viewer = shelf
    check_source(client, owner, org)
    recalls.status = 503
    _, run_id = start(client, researcher, org, STANDARD)
    for _ in range(12):
        drive()
        clock.advance(minutes=10)
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "completed_partial", run["status_reason"]
    assert searches(run) == [] and searches(run, "failed_final")
    assert "secret internal error" not in json.dumps(run)
    press = read(client, viewer, org, run, PRESS)
    assert metric(press, "recalls") is None
    assert press["detail"]["recalls"] is None

    # The next mission is told the source is failing and does not lean on it.
    asked = len(recalls.asked)
    _, later_id = start(client, researcher, org, STANDARD | {"name": "Later"})
    drive()
    later = run_of(client, researcher, org, later_id)
    assert later["status"] == "completed"
    assert len(recalls.asked) == asked
    assert (
        "The last call to the recalls source failed, so recalls are not looked up in this run. "
        "Check it under Data sources."
    ) in later["result"]["notes"]
