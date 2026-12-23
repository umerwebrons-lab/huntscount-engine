"""Daily reference exchange rates (European Central Bank data) from the Frankfurter API.

A reference rate is not the rate a bank or payment service will give: a quote converted with
it is an estimate until the real payment rate is known.
"""

from datetime import date
from decimal import Decimal
from typing import Any

from pydantic import BaseModel

from huntscout.modules.providers import http

KEY = "frankfurter"
URL = "https://api.frankfurter.dev/v1/latest"
PAGE = "https://frankfurter.dev"


class Rate(BaseModel):
    base: str
    quote: str
    # Units of the quote currency for one unit of the base currency.
    rate: str
    date: date


def parse(payload: Any, base: str, quote: str) -> Rate:
    rates = payload.get("rates") if isinstance(payload, dict) else None
    value = rates.get(quote) if isinstance(rates, dict) else None
    if not isinstance(value, Decimal | int) or isinstance(value, bool) or value <= 0:
        raise http.ProviderError(f"The source has no rate for {base} to {quote}.")
    return Rate(base=base, quote=quote, rate=str(value), date=date.fromisoformat(payload["date"]))


def latest(base: str, quote: str) -> Rate:
    response = http.get_json(
        KEY,
        URL,
        params={"base": base, "symbols": quote},
        not_found=f"The source does not publish {base} or {quote}.",
    )
    return parse(response.data, base, quote)


def check() -> str:
    rate = latest("USD", "CNY")
    return f"1 USD = {rate.rate} CNY on {rate.date.isoformat()}."
