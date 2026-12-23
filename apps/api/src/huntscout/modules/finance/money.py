"""Decimal helpers. Nothing is rounded until a value is presented."""

from collections.abc import Callable
from decimal import ROUND_CEILING, ROUND_HALF_UP, Context, Decimal, InvalidOperation, localcontext
from functools import wraps
from typing import Annotated

from pydantic import BeforeValidator, Field

CONTEXT = Context(prec=34, rounding=ROUND_HALF_UP)
ZERO = Decimal(0)
ONE = Decimal(1)
_LIMIT = Decimal("1e12")
_CENT = Decimal("0.01")
_FOUR = Decimal("0.0001")


def exact[**P, R](fn: Callable[P, R]) -> Callable[P, R]:
    """Run a calculation with the engine's precision, whatever the caller's context is."""

    @wraps(fn)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        with localcontext(CONTEXT):
            return fn(*args, **kwargs)

    return wrapper


def to_decimal(value: object) -> Decimal:
    """Accepts strings, integers and Decimals. Floats are refused: they cannot carry cents."""
    if isinstance(value, bool | float):
        raise ValueError('send numbers as strings, for example "12.50"')
    if isinstance(value, Decimal):
        number = value
    elif isinstance(value, int):
        number = Decimal(value)
    elif isinstance(value, str):
        try:
            number = Decimal(value.strip())
        except InvalidOperation as exc:
            raise ValueError("not a decimal number") from exc
    else:
        raise ValueError("not a decimal number")
    if not number.is_finite():
        raise ValueError("must be a finite number")
    if abs(number) > _LIMIT:
        raise ValueError("number is too large")
    exponent = number.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -10:
        raise ValueError("at most 10 decimal places")
    return number


Number = Annotated[Decimal, BeforeValidator(to_decimal)]
Money = Annotated[Decimal, BeforeValidator(to_decimal), Field(ge=0)]
Rate = Annotated[Decimal, BeforeValidator(to_decimal), Field(ge=0, le=1)]
# Duty can exceed 100% of value (antidumping orders do), so it has a wider bound.
DutyRate = Annotated[Decimal, BeforeValidator(to_decimal), Field(ge=0, le=10)]


def money2(value: Decimal) -> str:
    return str(value.quantize(_CENT, rounding=ROUND_HALF_UP))


def money4(value: Decimal) -> str:
    return str(value.quantize(_FOUR, rounding=ROUND_HALF_UP))


def rate4(value: Decimal) -> str:
    return str(value.quantize(_FOUR, rounding=ROUND_HALF_UP))


def ceil_units(value: Decimal) -> int:
    return int(value.to_integral_value(rounding=ROUND_CEILING))


def clamp(value: Decimal, low: Decimal, high: Decimal) -> Decimal:
    return max(low, min(high, value))
