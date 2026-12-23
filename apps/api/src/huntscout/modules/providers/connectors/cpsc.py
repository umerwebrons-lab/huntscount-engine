"""US Consumer Product Safety Commission recalls, from the public SaferProducts web service.

Recall text is written by third parties and is untrusted: it is cut to length and shown as
plain text. A recall is a fact about one product, not a verdict on a whole product type.
"""

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel

from huntscout.modules.providers import http

KEY = "cpsc_recalls"
URL = "https://www.saferproducts.gov/RestWebServices/Recall"
PAGE = "https://www.cpsc.gov/Recalls"
MAX_RECALLS = 50


class Recall(BaseModel):
    number: str
    date: date | None
    title: str
    url: str | None
    description: str
    products: list[str]
    hazards: list[str]
    remedies: list[str]
    made_in: list[str]
    units: str | None


class RecallResult(BaseModel):
    query: str
    total: int
    recalls: list[Recall]


def _text(value: Any, limit: int = 300) -> str:
    return value.strip()[:limit] if isinstance(value, str) else ""


def _names(items: Any, field: str, limit: int = 300) -> list[str]:
    rows = items if isinstance(items, list) else []
    return [
        _text(row.get(field), limit)
        for row in rows
        if isinstance(row, dict) and _text(row.get(field))
    ]


def _date(value: Any) -> date | None:
    try:
        return datetime.fromisoformat(value).date() if isinstance(value, str) else None
    except ValueError:
        return None


def parse(payload: Any) -> list[Recall]:
    recalls = []
    for row in payload if isinstance(payload, list) else []:
        if not isinstance(row, dict):
            continue
        url = _text(row.get("URL"), 500)
        products = row.get("Products")
        units = next(iter(_names(products, "NumberOfUnits")), None)
        recalls.append(
            Recall(
                number=_text(row.get("RecallNumber"), 40),
                date=_date(row.get("RecallDate")),
                title=_text(row.get("Title")),
                # Only links to the commission's own site are passed on.
                url=url if url.startswith("https://www.cpsc.gov/") else None,
                description=_text(row.get("Description"), 600),
                products=_names(products, "Name")[:5],
                hazards=_names(row.get("Hazards"), "Name", 400)[:3],
                remedies=_names(row.get("RemedyOptions"), "Option", 60)[:5],
                made_in=_names(row.get("ManufacturerCountries"), "Country", 60)[:5],
                units=units,
            )
        )
    recalls.sort(key=lambda r: r.date or date.min, reverse=True)
    return recalls


def search(product: str) -> RecallResult:
    # The parameter name is exact: the service ignores a misspelt one and returns every recall.
    response = http.get_json(KEY, URL, params={"format": "json", "ProductName": product})
    recalls = parse(response.data)
    return RecallResult(query=product, total=len(recalls), recalls=recalls[:MAX_RECALLS])


def check() -> str:
    result = search("garlic press")
    return f"Answered a product search with {result.total} recall(s)."
