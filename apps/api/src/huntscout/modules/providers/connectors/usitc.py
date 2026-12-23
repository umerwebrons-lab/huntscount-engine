"""US Harmonized Tariff Schedule from the USITC public REST service.

Gives the general (column 1) duty rate for a tariff line. It does not give additional duties
such as Section 301, Section 232 or reciprocal tariffs: those are flagged, never guessed.
The service refuses unfamiliar User-Agent strings, so the HTTP library's own is sent.
"""

import re
from decimal import Decimal
from typing import Any

from pydantic import BaseModel

from huntscout.modules.providers import http

KEY = "usitc_hts"
BASE = "https://hts.usitc.gov/reststop"
PAGE = "https://hts.usitc.gov/search?query="
MAX_LINES = 60

_PERCENT = re.compile(r"^(\d+(?:\.\d+)?)%$")
# How Chapter 99 publishes a duty that is added to the ordinary one.
_ADDED = re.compile(r"applicable subheading\s*\+\s*(\d+(?:\.\d+)?)%", re.IGNORECASE)
_CHAPTER_99 = re.compile(r"99\d\d\.\d\d(?:\.\d\d)?")


class TariffLine(BaseModel):
    hts: str
    indent: int
    description: str
    # The general rate as published, taken from the parent line when this line has none.
    general: str
    inherited_from: str | None
    # The rate as a fraction when it is a plain percentage or "Free"; None for specific or
    # compound rates such as "$1.509/kg", which cannot be applied to a value alone.
    general_rate: str | None
    # For a Chapter 99 line that reads "the duty provided in the applicable subheading + 25%":
    # the added part as a fraction. Whether it applies to a product is the importer's call.
    additional_rate: str | None
    special: str
    other: str
    units: list[str]
    footnotes: list[str]
    # Chapter 99 headings named by the line: a sign that additional duties may apply.
    see_also: list[str]


class TariffResult(BaseModel):
    query: str
    release: str | None
    total: int
    lines: list[TariffLine]


def parse_rate(text: str) -> Decimal | None:
    cleaned = text.strip()
    if cleaned.lower() == "free":
        return Decimal(0)
    match = _PERCENT.match(cleaned)
    return Decimal(match.group(1)) / 100 if match else None


def parse_additional(text: str) -> Decimal | None:
    match = _ADDED.search(text)
    return Decimal(match.group(1)) / 100 if match else None


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def parse_lines(payload: Any) -> list[TariffLine]:
    rows = [row for row in payload if isinstance(row, dict) and _text(row.get("htsno"))]
    rated = {_text(r["htsno"]): _text(r.get("general")) for r in rows if _text(r.get("general"))}
    lines = []
    for row in rows:
        hts = _text(row["htsno"])
        general, parent = _text(row.get("general")), None
        if not general:
            # A statistical line carries no rate of its own: its 8-digit parent's rate applies.
            parents = [code for code in rated if hts.startswith(code) and code != hts]
            if parents:
                parent = max(parents, key=len)
                general = rated[parent]
        footnotes = [
            _text(note.get("value"))
            for note in row.get("footnotes") or []
            if isinstance(note, dict) and _text(note.get("value"))
        ]
        rate = parse_rate(general) if general else None
        added = parse_additional(general)
        indent = _text(row.get("indent"))
        lines.append(
            TariffLine(
                hts=hts,
                indent=int(indent) if indent.isdigit() else 0,
                description=_text(row.get("description"))[:600],
                general=general,
                inherited_from=parent,
                general_rate=None if rate is None else str(rate),
                additional_rate=None if added is None else str(added),
                special=_text(row.get("special"))[:400],
                other=_text(row.get("other")),
                units=[_text(u) for u in row.get("units") or [] if _text(u)],
                footnotes=footnotes,
                see_also=sorted(set(_CHAPTER_99.findall(" ".join(footnotes)))),
            )
        )
    return lines


def current_release(payload: Any) -> str | None:
    for release in payload if isinstance(payload, list) else []:
        if isinstance(release, dict) and release.get("status") == "current":
            return _text(release.get("title")) or _text(release.get("name")) or None
    return None


def search(query: str) -> TariffResult:
    found = http.get_json(KEY, f"{BASE}/search", params={"keyword": query})
    releases = http.get_json(KEY, f"{BASE}/releaseList")
    lines = parse_lines(found.data if isinstance(found.data, list) else [])
    return TariffResult(
        query=query,
        release=current_release(releases.data),
        total=len(lines),
        lines=lines[:MAX_LINES],
    )


def check() -> str:
    """A real call: the current revision name proves the service answers and parses."""
    release = current_release(http.get_json(KEY, f"{BASE}/releaseList").data)
    if release is None:
        raise http.ProviderError("The tariff service answered, but named no current revision.")
    return f"Current schedule: {release}."
