"""Public interest in a mission: which article is read, what its views say, and what they do not."""

import json
from datetime import UTC, datetime

import httpx
import pytest

from huntscout.modules.providers import http
from huntscout.modules.research import analysis, kind

from .test_compliance import BOARD, BOTTLE, LAMP, PRESS, STAND, TOWEL, shelf  # noqa: F401
from .test_opportunities import (
    by_asin,
    doubts,
    levers,
    opportunities,
    opportunity,
    team,  # noqa: F401
)
from .test_research import API, clock, drive, mission, run_of, start  # noqa: F401

# --- the article -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "words,titles,expected",
    [
        ("garlic press", ["Garlic press", "Jessica Garlick"], "Garlic press"),
        ("garlic press", ["Press (album)", "Garlic Presses"], "Garlic Presses"),
        ("lunch box", ["Lunchbox", "Lunch boxes"], "Lunch boxes"),
        # An article about something else, or about more than the thing, is not taken.
        ("garlic press", ["Garlic", "Press", "Garlic press museum"], None),
        # One word is too little to choose by: "Tong" is not about kitchen tongs.
        ("tong", ["Tong", "Tongs"], None),
        ("lamp", ["Lamp"], None),
        ("phone stand", [], None),
        ("", ["Anything"], None),
    ],
)
def test_only_an_article_named_exactly_as_the_thing_is_read(words, titles, expected):
    assert kind.article_for(words, titles) == expected


# --- a mission ---------------------------------------------------------------------------------

TODAY = datetime.now(UTC).date()
NOW = analysis.MONTH_NAMES[TODAY.month - 1]
OTHER = TODAY.month % 12 + 1  # next calendar month: never the month of today's readings
LATER = analysis.MONTH_NAMES[OTHER - 1]


def views(busy=None, growing=False, mild=False):
    """Thirty-six complete months: 1,000 views each, more in the busy calendar month."""
    last = TODAY.year * 12 + TODAY.month - 2
    items = []
    for place, index in enumerate(range(last - 35, last + 1)):
        year, month = index // 12, index % 12 + 1
        count = 1500 if growing and place >= 24 else 1000
        if month == busy:
            count = 1300 if mild else 2000
        items.append({"timestamp": f"{year:04d}{month:02d}0100", "views": count})
    return {"items": items}


TITLES = {
    "garlic press": ["Garlic press", "Jessica Garlick"],
    "bath towel": ["Bath towel"],
    "phone stand": ["Phone stands"],
    "water bottle": ["Water bottle"],
    "cutting board": ["Cutting", "Board game"],
}
VIEWS = {
    "Amazon_(company)": views(),
    "Garlic_press": views(busy=TODAY.month),
    "Bath_towel": views(growing=True),
    "Phone_stands": views(busy=OTHER),
    "Water_bottle": views(busy=TODAY.month, mild=True),
}
# The lamp is left out: one word is too little to choose an article by.
KINDS = ["bath towel", "cutting board", "garlic press", "phone stand", "toy ball", "water bottle"]


class Wikipedia:
    """Stands in for the search and the page-views service, recording what was asked."""

    def __init__(self) -> None:
        self.searched: list[str] = []
        self.read: list[str] = []
        self.status: int | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.status is not None:
            return httpx.Response(self.status, text="<html>secret internal error</html>")
        if request.url.host == "en.wikipedia.org":
            words = request.url.params["search"]
            self.searched.append(words)
            return httpx.Response(200, json=[words, TITLES.get(words, []), [], []])
        assert request.url.host == "wikimedia.org", request.url
        title = request.url.path.split("/all-access/user/")[1].split("/monthly/")[0]
        self.read.append(title)
        if title not in VIEWS:
            return httpx.Response(404, json={"detail": "no data"})
        return httpx.Response(200, json=VIEWS[title])


@pytest.fixture
def wikipedia(offline):
    stand_in = Wikipedia()
    http.transport = httpx.MockTransport(stand_in)
    return stand_in


def check_source(client, owner, org):
    checked = client.post(f"{API}/providers/wikimedia_pageviews/test", headers=owner.headers(org))
    assert checked.status_code == 200 and checked.json()["ok"] is True, checked.text


STANDARD = mission(depth="standard")
NOT_CHECKED = (
    "Public interest is not read: the page-views source has not answered a check in this "
    "workspace yet. Check it under Data sources, then start a mission again."
)


def lookups(run, status="succeeded"):
    return [
        step["title"].removeprefix('Read public interest in "').removesuffix('"')
        for step in run["steps"]
        if step["kind"] == "interest_lookup" and step["status"] == status
    ]


def finish(client, account, org, body):
    _, run_id = start(client, account, org, body)
    drive()
    return run_of(client, account, org, run_id)


def read(client, account, org, run, asin):
    items = by_asin(opportunities(client, account, org, run["id"]))
    return opportunity(client, account, org, items[asin]["id"])


def test_a_mission_reads_public_interest_and_scores_nothing_by_it(shelf, wikipedia):  # noqa: F811
    client, org, owner, researcher, viewer = shelf

    # Before the source has answered a check, nothing is read and the run says why.
    first = finish(client, researcher, org, STANDARD)
    assert first["status"] == "completed"
    assert NOT_CHECKED in first["result"]["notes"]
    assert lookups(first) == [] and wikipedia.searched == []
    assert first["result"]["counts"]["interest_lookups"] == 0
    before = read(client, viewer, org, first, PRESS)
    assert before["detail"]["interest"] is None
    assert 'Public interest in "garlic press" was not read in this run.' in levers(before)

    check_source(client, owner, org)
    estimate = client.post(
        f"{API}/missions/estimate", json=STANDARD, headers=researcher.headers(org)
    ).json()
    assert NOT_CHECKED not in estimate["notes"]
    assert {
        "title": "Interest",
        "detail": "Read three years of public interest in 6 kinds of product.",
    } in estimate["stages"]
    assert estimate["provider_calls"] == {"low": 0, "high": 12}

    run = finish(client, researcher, org, STANDARD | {"name": "With interest"})
    assert run["status"] == "completed", run["status_reason"]
    assert lookups(run) == KINDS
    assert wikipedia.searched == KINDS
    assert wikipedia.read == [
        "Amazon_(company)",
        "Bath_towel",
        "Garlic_press",
        "Phone_stands",
        "Water_bottle",
    ]
    # One call to find the article, and one more where there is an article to read.
    assert run["spent"]["provider_calls"] == 6 + 4
    assert run["result"]["counts"]["interest_lookups"] == 6
    stages = [step["stage"] for step in run["steps"]]
    assert stages.index("interest") < stages.index("analyse")
    summaries = {step["title"]: step["output"]["summary"] for step in run["steps"]}
    assert summaries['Read public interest in "garlic press"'] == (
        '"garlic press": 36 months of page views of the article "Garlic press".'
    )
    assert summaries['Read public interest in "cutting board"'] == (
        '"cutting board": no English Wikipedia article has exactly that name.'
    )

    # The busy month is this month, which is when the sales figures were read.
    press = read(client, viewer, org, run, PRESS)
    seen = press["detail"]["interest"]
    assert (seen["words"], seen["article"], seen["peak_months"]) == (
        "garlic press",
        "Garlic press",
        [TODAY.month],
    )
    assert seen["url"] == "https://en.wikipedia.org/wiki/Garlic_press"
    assert len(seen["months"]) == 36 and seen["typical_views"] == 1083
    assert seen["change"] == "0.0000"
    said = {finding["key"]: finding for finding in press["detail"]["findings"]}
    assert said["interest_season"]["text"] == (
        f'Page views of the English Wikipedia article "Garlic press" are highest in {NOW}, at '
        "1.85 times a typical month. That is when people look the thing up, which is not the "
        "same as when it sells on Amazon."
    )
    assert said["interest_season"]["evidence"] == ["interest.peak", "interest.article"]
    assert said["interest_change"]["text"] == (
        'Views of the English Wikipedia article "Garlic press" in the last twelve months were '
        "about the same as in the twelve months before."
    )
    doubt = doubts(press)["seasonal_reading"]
    assert doubt["severity"] == "caution" and doubt["evidence"] == ["interest.peak"]
    assert doubt["text"] == (
        f"The figures were read in {NOW}, when interest in this kind of thing runs at 1.85 "
        "times a typical month. Twelve months of sales may come to less than twelve times "
        "this one."
    )
    assert "Page views show interest, not sales" in levers(press)

    items = by_asin(opportunities(client, viewer, org, run["id"]))
    evidence = client.get(
        f"{API}/opportunities/{items[PRESS]['id']}/evidence", headers=viewer.headers(org)
    ).json()
    facts = {fact["key"]: fact for fact in evidence}
    assert (facts["interest.article"]["value"], facts["interest.article"]["data_class"]) == (
        "Garlic press",
        "platform_estimate",
    )
    assert (facts["interest.views"]["value"], facts["interest.views"]["data_class"]) == (
        "1,083",
        "observed",
    )
    assert facts["interest.views"]["source"] == "Interest over time (Wikipedia page views)"
    assert facts["interest.peak"]["value"] == f"{NOW} at 1.85 times a typical month"
    assert facts["interest.change"]["value"] == "0%"

    # Interest is evidence and an argument. No part of the score is taken from it.
    earlier = by_asin(opportunities(client, viewer, org, first["id"]))
    assert items[PRESS]["score"] == earlier[PRESS]["score"]

    # A busy month that is not the month of the reading is a note, not a caution.
    stand = read(client, viewer, org, run, STAND)
    assert stand["detail"]["interest"]["article"] == "Phone stands"
    doubt = doubts(stand)["seasonal"]
    assert doubt["severity"] == "note"
    assert doubt["text"] == (
        f"Interest in this kind of thing is seasonal, highest in {LATER}. The sales figures "
        f"are one reading, taken in {NOW}."
    )

    # Read in a month that is a little busier than most: said, as a note.
    bottle = read(client, viewer, org, run, BOTTLE)
    doubt = doubts(bottle)["seasonal_reading"]
    assert doubt["severity"] == "note"
    assert doubt["text"].startswith(f"The figures were read in {NOW}, when interest in this kind")
    assert "runs at 1.27 times a typical month" in doubt["text"]

    # Steady through the year and half as many views again as the year before.
    towel = read(client, viewer, org, run, TOWEL)
    said = {finding["key"]: finding for finding in towel["detail"]["findings"]}
    assert said["interest_steady"]["text"].startswith(
        'Page views of the English Wikipedia article "Bath towel" show no month that stands 15%'
    )
    assert said["interest_change"]["text"] == (
        'Views of the English Wikipedia article "Bath towel" in the last twelve months were '
        "50% higher than in the twelve months before."
    )
    assert towel["detail"]["interest"]["change"] == "0.5000"
    assert "seasonal" not in doubts(towel) and "seasonal_reading" not in doubts(towel)

    # No article of that name: nothing is said, and the result says what was missing.
    board = read(client, viewer, org, run, BOARD)
    assert board["detail"]["interest"] == {"words": "cutting board", "article": None}
    assert 'No English Wikipedia article is named exactly "cutting board"' in levers(board)
    assert not any(key.startswith("seasonal") for key in doubts(board))

    # One word names too many things: no article is looked for, and the result says so.
    lamp = read(client, viewer, org, run, LAMP)
    assert lamp["detail"]["interest"] is None
    assert 'One word ("lamp") is too little to choose a Wikipedia article by' in levers(lamp)

    # A second mission asks nothing again while the answers are fresh.
    asked = (len(wikipedia.searched), len(wikipedia.read))
    again = finish(client, researcher, org, STANDARD | {"name": "Again"})
    assert again["status"] == "completed" and lookups(again) == KINDS
    assert (len(wikipedia.searched), len(wikipedia.read)) == asked
    assert again["spent"]["provider_calls"] == 0


def test_a_quick_mission_reads_no_interest_and_does_not_mention_it(shelf, wikipedia):  # noqa: F811
    client, org, owner, researcher, _ = shelf
    check_source(client, owner, org)
    run = finish(client, researcher, org, mission())
    assert run["status"] == "completed"
    assert lookups(run) == [] and wikipedia.searched == []
    assert not any("nterest" in note for note in run["result"]["notes"])


def test_a_page_views_source_that_fails_leaves_a_gap(shelf, wikipedia, clock):  # noqa: F811
    client, org, owner, researcher, viewer = shelf
    check_source(client, owner, org)
    wikipedia.status = 503
    _, run_id = start(client, researcher, org, STANDARD)
    for _ in range(12):
        drive()
        clock.advance(minutes=10)
    run = run_of(client, researcher, org, run_id)
    assert run["status"] == "completed_partial", run["status_reason"]
    assert lookups(run) == [] and lookups(run, "failed_final")
    assert "secret internal error" not in json.dumps(run)
    assert read(client, viewer, org, run, PRESS)["detail"]["interest"] is None

    later = finish(client, researcher, org, STANDARD | {"name": "Later"})
    assert later["status"] == "completed"
    assert (
        "The last call to the page-views source failed, so public interest is not read in this "
        "run. Check it under Data sources."
    ) in later["result"]["notes"]


def test_an_unfinished_month_is_left_out_and_named(shelf, wikipedia, monkeypatch):  # noqa: F811
    client, org, owner, researcher, viewer = shelf
    unfinished = views()
    unfinished["items"][-1]["views"] = 10
    monkeypatch.setitem(VIEWS, "Garlic_press", unfinished)
    stamp = unfinished["items"][-1]["timestamp"]
    month, named = f"{stamp[:4]}-{stamp[4:6]}", analysis.MONTH_NAMES[int(stamp[4:6]) - 1]

    check_source(client, owner, org)
    run = finish(client, researcher, org, STANDARD)
    assert run["status"] == "completed", run["status_reason"]
    press = read(client, viewer, org, run, PRESS)
    seen = press["detail"]["interest"]
    assert seen["left_out"] == {"month": month, "views": 10}
    assert len(seen["months"]) == 35 and seen["months"][-1]["month"] != month
    # Left in, the ten views would have pulled the yearly average down to 917.
    assert seen["typical_views"] == 1000 and seen["change"] == "0.0000"

    items = by_asin(opportunities(client, viewer, org, run["id"]))
    evidence = client.get(
        f"{API}/opportunities/{items[PRESS]['id']}/evidence", headers=viewer.headers(org)
    ).json()
    method = {fact["key"]: fact for fact in evidence}["interest.views"]["method"]
    assert method.endswith(
        f" {named} {stamp[:4]} is not among them: the source had counted only 10 views for it "
        "when it was read."
    )

    # A month that was counted in full is not mentioned.
    towel = read(client, viewer, org, run, TOWEL)
    assert towel["detail"]["interest"]["left_out"] is None
