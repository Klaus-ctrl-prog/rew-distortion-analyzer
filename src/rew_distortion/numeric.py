"""Zentrale numerische Prüfungen (Spezifikation 1.3, §4 Regel 3, §4 Regel 3a, §6 „Grundsatz“).

Ein Wert, der nicht endlich oder nicht darstellbar ist, wird nie stillschweigend verarbeitet.
Stattdessen gilt INVALID_VALUE. Eine Plausibilitätsgrenze für dBFS-Werte wird hier nicht festgelegt
(§9 Nr. 16 bleibt OFFEN); geprüft wird ausschließlich die Darstellbarkeit im Gleitkommaformat.
"""

from __future__ import annotations

import math
from typing import TypeGuard

from .exceptions import InvalidValueError


def is_finite_number(x: object) -> TypeGuard[int | float]:
    """True für endliche int/float ohne bool. Übergroße Ganzzahlen sind nicht darstellbar, also
    nicht endlich (N1).
    """
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:
        return False


def require_finite(x: object, what: str) -> float:
    if not is_finite_number(x):
        raise InvalidValueError(f"{what} ist nicht endlich oder nicht darstellbar")
    return float(x)


def require_positive_finite(x: object, what: str) -> float:
    value = require_finite(x, what)
    if value <= 0:
        raise InvalidValueError(f"{what} muss > 0 sein")
    return value
