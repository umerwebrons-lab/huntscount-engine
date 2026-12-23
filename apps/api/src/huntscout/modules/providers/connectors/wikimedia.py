"""Monthly page views of an English Wikipedia article, from the Wikimedia Analytics API.

Used as a free proxy for public interest in a product type and for its seasonality. It is
not search volume and not demand on Amazon; the screen says so wherever it is shown.
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from urllib.parse import quote

from pydantic import BaseModel

from huntscout.modules.providers import http

KEY = "wikimedia_pageviews"
BASE = (
    "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user"
)
SEARCH = "https://en.wikipedia.org/w/api.php"
ARTICLE = "https://en.wikipedia.org/wiki/"
MONTHS = 36
_TWO = Decimal("0.01")


class Month(BaseModel):
    month: str
    views: int


class Season(BaseModel):
    # Calendar month, 1 to 12.
    month: int
    # Average views in this calendar month over the average month; 1.00 is a typical month.
    index: str


class Interest(BaseModel):
    article: str
    months: list[Month]
    # Empty when there are under 24 months of data: one year cannot show a repeating pattern.
    seasonality: list[Season]
    peak_months: list[int]
    # The newest month, when the source had plainly not finished counting it. It is not in
    # `months` and not in any figure worked out from them.
    left_out: Month | None = None


class Titles(BaseModel):
    query: str
    titles: list[str]


def user_agent(contact: str | None) -> str:
    """Wikimedia asks every client to identify itself and give a way to be reached."""
    return f"HuntScoutEngine/0.1 ({contact or 'private research tool'})"


def page_url(article: str) -> str:
    return ARTICLE + quote(article.replace(" ", "_"), safe="")


def window(today: date) -> tuple[str, str]:
    """The last 36 complete months, as the first day of the first and of the last month."""
    last = today.year * 12 + today.month - 2
    first = last - (MONTHS - 1)

    def stamp(index: int) -> str:
        return f"{index // 12:04d}{index % 12 + 1:02d}01"

    return stamp(first), stamp(last)


def parse(payload: Any) -> list[Month]:
    items = payload.get("items") if isinstance(payload, dict) else None
    months = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        stamp, views = item.get("timestamp"), item.get("views")
        if isinstance(stamp, str) and len(stamp) >= 6 and isinstance(views, int) and views >= 0:
            months.append(Month(month=f"{stamp[:4]}-{stamp[4:6]}", views=views))
    return sorted(months, key=lambda m: m.month)


def complete(months: list[Month]) -> tuple[list[Month], Month | None]:
    """Leaves out a newest month that the source has plainly not finished counting.

    The newest month sometimes arrives with a handful of views and fills in later (seen on
    2026-12-23: 10 views after months of about 450). Counted as it stands, it drags the last
    year down and makes its calendar month look quiet. A month under a quarter of the middle
    one of the three before it is taken to be unfinished.
    """
    if len(months) < 4:
        return months, None
    *earlier, last = months
    middle = sorted(month.views for month in earlier[-3:])[1]
    if middle > 0 and last.views * 4 < middle:
        return earlier, last
    return months, None


def seasonality(months: list[Month]) -> list[Season]:
    total = sum(m.views for m in months)
    if len(months) < 24 or total == 0:
        return []
    typical = Decimal(total) / len(months)
    seasons = []
    for calendar in range(1, 13):
        views = [m.views for m in months if int(m.month[5:7]) == calendar]
        if not views:
            return []
        index = (Decimal(sum(views)) / len(views) / typical).quantize(_TWO, ROUND_HALF_UP)
        seasons.append(Season(month=calendar, index=str(index)))
    return seasons


def peaks(seasons: list[Season]) -> list[int]:
    """Calendar months at least 15% above a typical month, strongest first."""
    high = [s for s in seasons if Decimal(s.index) >= Decimal("1.15")]
    return [s.month for s in sorted(high, key=lambda s: Decimal(s.index), reverse=True)]


def parse_titles(payload: Any) -> list[str]:
    """The search answers with [words, [titles], [summaries], [links]]."""
    titles = payload[1] if isinstance(payload, list) and len(payload) > 1 else []
    return [t.strip()[:200] for t in titles if isinstance(t, str) and t.strip()][:5]


def find(words: str, contact: str | None) -> Titles:
    """Article titles that match some words, best first."""
    response = http.get_json(
        KEY,
        SEARCH,
        params={
            "action": "opensearch",
            "search": words,
            "limit": "5",
            "namespace": "0",
            "redirects": "resolve",
            "format": "json",
        },
        headers={"User-Agent": user_agent(contact)},
    )
    return Titles(query=words, titles=parse_titles(response.data))


def pageviews(article: str, today: date, contact: str | None) -> Interest:
    title = article.strip().replace(" ", "_")
    start, end = window(today)
    response = http.get_json(
        KEY,
        f"{BASE}/{quote(title, safe='')}/monthly/{start}/{end}",
        headers={"User-Agent": user_agent(contact)},
        not_found="No English Wikipedia article has exactly that title, or it has no views.",
    )
    months, left_out = complete(parse(response.data))
    seasons = seasonality(months)
    return Interest(
        article=title.replace("_", " "),
        months=months,
        seasonality=seasons,
        peak_months=peaks(seasons),
        left_out=left_out,
    )


def check(today: date, contact: str | None) -> str:
    interest = pageviews("Amazon (company)", today, contact)
    return f"Returned {len(interest.months)} months of page views."
