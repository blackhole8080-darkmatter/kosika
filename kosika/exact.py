"""The last digit of `exp`, `log` and `power`, the same in every engine.

A processor's own `exp` and `pow` may be wrong in the last digit, and two
languages are wrong in different places. Kosika rounds these answers to nine
places, which hides that, except when the answer is large or falls almost
exactly between two roundings. Only then is the answer worked out again with
many more digits. native/exact.go does the same.
"""

from __future__ import annotations

import decimal
import math
from typing import Any, Callable

PLACES = 9
#: A little more than either engine's library can be wrong by.
_DOUBT = 2.0**-50
_CAREFUL = decimal.Context(prec=60, Emax=decimal.MAX_EMAX, Emin=decimal.MIN_EMIN)


def _settled(quick: float, careful: Callable[[], decimal.Decimal]) -> float:
    if quick == 0 or not math.isfinite(quick):
        return quick
    low, high = quick * (1 - _DOUBT), quick * (1 + _DOUBT)
    if round(low, PLACES) == round(high, PLACES):
        return quick
    return float(careful())


def exp(value: Any) -> float:
    """e to a power. OverflowError when it is too large to hold."""

    x = float(value)
    return _settled(math.exp(x), lambda: _CAREFUL.exp(decimal.Decimal(x)))


def log(value: Any) -> float:
    return _settled(
        math.log(value), lambda: _CAREFUL.ln(decimal.Decimal(value))
    )


def power(base: Any, exponent: Any) -> float:
    """A decimal power. OverflowError when it is too large to hold."""

    x, y = float(base), float(exponent)
    return _settled(
        x**y, lambda: _CAREFUL.power(decimal.Decimal(x), decimal.Decimal(y))
    )
