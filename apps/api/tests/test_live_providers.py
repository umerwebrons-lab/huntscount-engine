"""Real calls to the free data sources. Opt-in: run with HS_LIVE_TESTS=1.

These prove that each service still answers in the shape the connectors read. They are
skipped by default so that the ordinary test run never depends on the network.
"""

import os
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from huntscout.modules.providers import http
from huntscout.modules.providers.connectors import cpsc, frankfurter, usitc, wikimedia

pytestmark = pytest.mark.skipif(
    os.environ.get("HS_LIVE_TESTS") != "1", reason="live calls are opt-in: set HS_LIVE_TESTS=1"
)


@pytest.fixture(autouse=True)
def online(offline: None) -> Iterator[None]:
    http.transport = None
    yield


def test_usitc_answers_a_code_and_names_the_current_revision() -> None:
    result = usitc.search("8205.51.30")
    assert result.release
    line = next(line for line in result.lines if line.hts == "8205.51.30")
    assert line.general_rate is not None and Decimal(line.general_rate) >= 0
    assert usitc.check().startswith("Current schedule:")


def test_usitc_publishes_added_duties_in_chapter_99() -> None:
    result = usitc.search("9903.88.03")
    line = next(line for line in result.lines if line.hts == "9903.88.03")
    assert line.additional_rate is not None


def test_cpsc_answers_a_product_search() -> None:
    result = cpsc.search("high chair")
    assert result.total > 0
    assert all(r.number for r in result.recalls)
    assert all(r.url is None or r.url.startswith("https://www.cpsc.gov/") for r in result.recalls)


def test_frankfurter_gives_a_positive_rate() -> None:
    rate = frankfurter.latest("USD", "CNY")
    assert Decimal(rate.rate) > 0


def test_wikimedia_finds_an_article_and_returns_three_years() -> None:
    titles = wikimedia.find("garlic press", None)
    assert titles.titles and titles.titles[0] == "Garlic press"
    interest = wikimedia.pageviews(titles.titles[0], datetime.now(UTC).date(), None)
    assert len(interest.months) == wikimedia.MONTHS
    assert len(interest.seasonality) == 12
