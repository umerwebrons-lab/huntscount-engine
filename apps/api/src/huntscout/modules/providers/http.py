"""Outbound HTTP for data sources: fixed hosts, timeouts, a size cap and a circuit breaker."""

import json
import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import httpx

MAX_BYTES = 8_000_000
TIMEOUT = httpx.Timeout(20.0, connect=10.0)
_FAILURES_TO_OPEN = 3
_OPEN_SECONDS = 60.0

# Tests replace this with a mock transport; nothing in the test suite reaches the network.
transport: httpx.BaseTransport | None = None

# provider key -> (consecutive failures, time the breaker opened)
_breakers: dict[str, tuple[int, float]] = {}


class ProviderError(Exception):
    """A data source did not answer usefully. The message is safe to show to a user."""

    def __init__(self, detail: str, status: int | None = None) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status = status


@dataclass(frozen=True)
class Response:
    data: Any
    status: int
    duration_ms: int


@dataclass(frozen=True)
class Call:
    """One request that really went out, whatever came back."""

    ok: bool
    status: int | None
    duration_ms: int


_recorder: ContextVar[list[Call] | None] = ContextVar("provider_calls", default=None)


@contextmanager
def recording() -> Iterator[list[Call]]:
    """Collects every real call made inside the block, including the ones that fail.

    Blocks nest: when one ends, its calls are also handed to the block around it.
    """
    calls: list[Call] = []
    outer = _recorder.get()
    token = _recorder.set(calls)
    try:
        yield calls
    finally:
        _recorder.reset(token)
        if outer is not None:
            outer.extend(calls)


def reset_breakers() -> None:
    _breakers.clear()


def _check_breaker(provider: str) -> None:
    failures, opened = _breakers.get(provider, (0, 0.0))
    if failures >= _FAILURES_TO_OPEN and time.monotonic() - opened < _OPEN_SECONDS:
        raise ProviderError("This source failed several times in a row. Try again in a minute.")


def _record(provider: str, healthy: bool, ok: bool, status: int | None, started: float) -> None:
    """Notes the call for the log and moves the breaker.

    A refusal of our own request (a 4xx) is ours to fix, not a sign the source is down, so
    it counts as healthy for the breaker while still being logged as a call that failed.
    """
    calls = _recorder.get()
    if calls is not None:
        calls.append(Call(ok, status, int((time.monotonic() - started) * 1000)))
    if healthy:
        _breakers.pop(provider, None)
    else:
        failures = _breakers.get(provider, (0, 0.0))[0] + 1
        _breakers[provider] = (failures, time.monotonic())


def request_json(
    provider: str,
    method: str,
    url: str,
    *,
    params: dict[str, str] | None = None,
    data: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
    not_found: str | None = None,
) -> Response:
    """One request to a fixed URL. Money in the answer stays exact: floats parse as Decimal.

    The response body is never put in an error message: it is untrusted text.
    """
    _check_breaker(provider)
    started = time.monotonic()
    try:
        with httpx.Client(transport=transport, timeout=TIMEOUT, follow_redirects=False) as client:
            response = client.request(method, url, params=params, data=data, headers=headers)
    except httpx.HTTPError as exc:
        _record(provider, False, False, None, started)
        raise ProviderError(f"The source could not be reached ({type(exc).__name__}).") from exc
    status = response.status_code

    if status == 404 and not_found:
        _record(provider, True, False, status, started)
        raise ProviderError(not_found, 404)
    if status != 200:
        _record(provider, status < 500 and status != 429, False, status, started)
        raise ProviderError(f"The source answered with status {status}.", status)
    if len(response.content) > MAX_BYTES:
        _record(provider, False, False, status, started)
        raise ProviderError("The source's answer was too large to accept.", status)
    try:
        parsed = json.loads(response.content, parse_float=Decimal)
    except ValueError as exc:
        _record(provider, False, False, status, started)
        raise ProviderError("The source's answer was not valid JSON.", status) from exc
    _record(provider, True, True, status, started)
    return Response(parsed, status, int((time.monotonic() - started) * 1000))


def get_json(provider: str, url: str, **kwargs: Any) -> Response:
    return request_json(provider, "GET", url, **kwargs)
