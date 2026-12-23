"""Reading a product file: columns, a suggested mapping and one typed value per cell.

Pure functions, no database. A cell that cannot be read is reported and left missing; it is
never guessed. File contents are untrusted text and are only ever parsed, never executed.
"""

import csv
import io
import re
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Literal

MAX_CHARS = 3_000_000
MAX_ROWS = 5_000
MAX_COLUMNS = 80

Kind = Literal["asin", "text", "money", "rating", "count", "rank", "measure"]


@dataclass(frozen=True)
class Target:
    key: str
    label: str
    kind: Kind
    limit: int = 0
    # Column headings that usually mean this field, compared without case or punctuation.
    aliases: tuple[str, ...] = ()


TARGETS: tuple[Target, ...] = (
    Target("asin", "ASIN", "asin", aliases=("asin", "productasin", "parentasin")),
    Target("title", "Title", "text", 500, ("title", "producttitle", "productname", "name")),
    Target("brand", "Brand", "text", 120, ("brand", "brandname")),
    Target("category", "Category", "text", 200, ("category", "maincategory", "categories")),
    Target("price", "Price", "money", aliases=("price", "currentprice", "buyboxprice", "avgprice")),
    Target(
        "rating", "Star rating", "rating", aliases=("rating", "stars", "reviewrating", "starrating")
    ),
    Target(
        "review_count",
        "Number of reviews",
        "count",
        aliases=("reviews", "reviewcount", "reviewscount", "numberofreviews", "ratingscount"),
    ),
    Target(
        "bsr", "Best Sellers Rank", "rank", aliases=("bsr", "salesrank", "bestsellersrank", "rank")
    ),
    Target(
        "monthly_sales",
        "Units sold a month (estimate)",
        "count",
        aliases=(
            "monthlysales",
            "estmonthlysales",
            "monthlyunitssold",
            "unitssold",
            "asinsales",
            "sales",
        ),
    ),
    Target(
        "monthly_revenue",
        "Revenue a month (estimate)",
        "money",
        aliases=("monthlyrevenue", "estmonthlyrevenue", "asinrevenue", "revenue"),
    ),
    Target(
        "seller_count",
        "Number of sellers",
        "count",
        aliases=(
            "sellers",
            "sellercount",
            "numberofsellers",
            "activesellers",
            "numberofactivesellers",
        ),
    ),
    Target(
        "weight_lb",
        "Weight (lb)",
        "measure",
        aliases=("weight", "weightlb", "weightlbs", "itemweight"),
    ),
    Target("length_in", "Length (in)", "measure", aliases=("length", "lengthin")),
    Target("width_in", "Width (in)", "measure", aliases=("width", "widthin")),
    Target("height_in", "Height (in)", "measure", aliases=("height", "heightin")),
)
BY_KEY = {target.key: target for target in TARGETS}

_ASIN = re.compile(r"^[A-Z0-9]{10}$")
_MISSING = {"", "-", "--", "n/a", "na", "null", "none", "nan", "unknown"}
_CENTS = Decimal("0.01")
_FOUR = Decimal("0.0001")


class FileProblem(Exception):
    """The file as a whole cannot be used. The message is safe to show."""


def normalise(heading: str) -> str:
    return re.sub(r"[^a-z0-9]", "", heading.lower())


def read(content: str) -> tuple[list[str], list[list[str]]]:
    """The column headings and the data rows of a delimited text file."""
    if len(content) > MAX_CHARS:
        raise FileProblem("The file is too large. The limit is about 3 MB.")
    text = content.lstrip("\ufeff")
    if "\x00" in text:
        raise FileProblem("This does not look like a text file. Save it as CSV and try again.")
    first = text.split("\n", 1)[0]
    delimiter = max((",", "\t", ";"), key=first.count)
    try:
        rows = [row for row in csv.reader(io.StringIO(text), delimiter=delimiter) if any(row)]
    except csv.Error as exc:
        raise FileProblem("The file could not be read as CSV.") from exc
    if not rows:
        raise FileProblem("The file is empty.")
    headers = [cell.strip()[:80] for cell in rows[0]]
    if len(headers) > MAX_COLUMNS:
        raise FileProblem(f"The file has more than {MAX_COLUMNS} columns.")
    if len(set(headers)) != len(headers) or not all(headers):
        raise FileProblem("Every column needs its own heading in the first row.")
    data = rows[1:]
    if not data:
        raise FileProblem("The file has headings but no rows.")
    if len(data) > MAX_ROWS:
        raise FileProblem(
            f"The file has more than {MAX_ROWS:,} rows. Split it and import the parts."
        )
    return headers, data


def suggest(headers: list[str]) -> dict[str, str | None]:
    """For each field, the column that most likely holds it. A person confirms the result."""
    by_name = {normalise(header): header for header in headers}
    taken: set[str] = set()
    mapping: dict[str, str | None] = {}
    for target in TARGETS:
        match = next(
            (
                by_name[alias]
                for alias in target.aliases
                if alias in by_name and by_name[alias] not in taken
            ),
            None,
        )
        mapping[target.key] = match
        if match:
            taken.add(match)
    return mapping


def _number(text: str) -> Decimal:
    cleaned = text.replace(",", "").replace("$", "").replace("#", "").replace("USD", "").strip()
    try:
        value = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError("is not a number") from exc
    if not value.is_finite():
        raise ValueError("is not a number")
    if value < 0:
        raise ValueError("is negative")
    return value


def _whole(text: str) -> int:
    value = _number(text)
    if value != value.to_integral_value():
        raise ValueError("is not a whole number")
    if value > 2_000_000_000:
        raise ValueError("is too large")
    return int(value)


def parse_cell(target: Target, raw: str) -> str | int | Decimal | None:
    """One cell as its typed value, or None when the cell is empty. Raises ValueError."""
    text = raw.strip()
    if text.lower() in _MISSING:
        return None
    if target.kind == "asin":
        asin = text.upper()
        if not _ASIN.match(asin):
            raise ValueError("is not a 10-character ASIN")
        return asin
    if target.kind == "text":
        # Stored as plain text, on one line. Formula characters are dealt with on export.
        return " ".join(text.split())[: target.limit]
    if target.kind == "money":
        value = _number(text)
        if value > Decimal("999999999"):
            raise ValueError("is too large")
        return value.quantize(_CENTS, ROUND_HALF_UP)
    if target.kind == "rating":
        value = _number(text)
        if value > 5:
            raise ValueError("is above 5")
        return value.quantize(_CENTS, ROUND_HALF_UP)
    if target.kind == "rank":
        rank = _whole(text)
        if rank < 1:
            raise ValueError("is below 1")
        return rank
    if target.kind == "count":
        return _whole(text)
    value = _number(text)
    if value > Decimal("99999"):
        raise ValueError("is too large")
    return value.quantize(_FOUR, ROUND_HALF_UP)


@dataclass
class Row:
    line: int
    asin: str | None = None
    values: dict[str, str | int | Decimal] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)


def parse_rows(
    headers: list[str], data: list[list[str]], mapping: dict[str, str | None]
) -> list[Row]:
    """Each data row as typed values. A row without a usable ASIN has `asin` left as None."""
    index = {header: position for position, header in enumerate(headers)}
    columns = [
        (BY_KEY[key], index[header]) for key, header in mapping.items() if header and key in BY_KEY
    ]
    rows = []
    for number, cells in enumerate(data, start=2):
        row = Row(line=number)
        for target, position in columns:
            raw = cells[position] if position < len(cells) else ""
            try:
                value = parse_cell(target, raw)
            except ValueError as exc:
                row.problems.append(f"{target.label} {exc}")
                continue
            if value is None:
                continue
            if target.key == "asin":
                row.asin = str(value)
            else:
                row.values[target.key] = value
        if row.asin is None and not any("ASIN" in problem for problem in row.problems):
            row.problems.append("ASIN is missing")
        rows.append(row)
    return rows
