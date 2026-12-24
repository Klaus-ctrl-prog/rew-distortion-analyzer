"""Parser für REW-Antworten (Spezifikation 1.3, §2 und §4).

Gemeinsame Regeln:
  - JSON wird aus den unveränderten Bytes geparst (UTF-8). Rohdaten erscheinen nicht in Meldungen.
  - Doppelte JSON-Schlüssel sind ein Strukturfehler (INVALID_DATA_LAYOUT; FESTLEGUNG).
  - NaN, Infinity und -Infinity werden als Gleitkommawerte eingelesen. Pflichtzahlen prüft der
    jeweilige Parser (INVALID_VALUE). Optionale Felder bleiben nicht endlich erhalten, damit
    NO_CALIBRATION (§6: „fehlt bzw. nicht endlich“) greifen kann.
  - Übergroße Ganzzahlen sind nicht darstellbar und gelten als nicht endlich (INVALID_VALUE, N1).
  - Diese Bibliothek führt keine Netzwerkzugriffe aus. check_http_status bewertet nur einen
    bereits empfangenen Status.
"""

from __future__ import annotations

import json
import math

from ..exceptions import (
    InvalidDataLayoutError,
    InvalidValueError,
    MeasurementNotFoundError,
    UnexpectedHttpStatusError,
)
from ..numeric import is_finite_number

_CONSTANTS = {"NaN": math.nan, "Infinity": math.inf, "-Infinity": -math.inf}

__all__ = [
    "load_json",
    "is_finite_number",
    "optional_number",
    "optional_string",
    "check_http_status",
]


def _constant(token: str) -> float:
    return _CONSTANTS[token]


def _pairs_no_duplicates(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise InvalidDataLayoutError("doppelte JSON-Schlüssel")
    return dict(pairs)


def load_json(raw: bytes):
    """Parst die unveränderten Bytes. Meldungen enthalten keine Rohdaten."""
    if not isinstance(raw, (bytes, bytearray)):
        raise TypeError("raw muss bytes sein")
    try:
        text = bytes(raw).decode("utf-8")
    except UnicodeDecodeError:
        raise InvalidDataLayoutError("kein gültiges UTF-8") from None
    try:
        return json.loads(text, object_pairs_hook=_pairs_no_duplicates, parse_constant=_constant)
    except json.JSONDecodeError:
        raise InvalidDataLayoutError("kein gültiges JSON") from None
    except RecursionError:
        raise InvalidDataLayoutError("JSON-Verschachtelung zu tief") from None
    except ValueError:
        # Python begrenzt die Stellenzahl von Ganzzahlen (N9). Das ist keine JSON-Syntaxfehler,
        # sondern eine nicht darstellbare Zahl.
        raise InvalidValueError("Zahl nicht darstellbar (Stellenzahl)") from None


def optional_number(m: dict, key: str) -> float | None:
    """Optionales Zahlenfeld. Fehlt das Feld oder ist es null, ergibt das None.

    Nicht endliche Werte bleiben erhalten (NO_CALIBRATION, §6). Ein falscher Typ ist ein
    Strukturfehler (FESTLEGUNG; die Spezifikation regelt diesen Fall nicht).
    """
    if key not in m or m[key] is None:
        return None
    v = m[key]
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise InvalidDataLayoutError(f"{key} hat einen falschen Typ")
    try:
        return float(v)
    except OverflowError:
        return math.inf


def optional_string(m: dict, key: str) -> str | None:
    if key not in m or m[key] is None:
        return None
    v = m[key]
    if not isinstance(v, str):
        raise InvalidDataLayoutError(f"{key} hat einen falschen Typ")
    return v


def check_http_status(status: int, raw: bytes) -> None:
    """Bewertet einen empfangenen HTTP-Status (§2). Keine Netzwerkaktion.

    200 ist gültig. 404 mit ``{"message": …}`` ergibt MEASUREMENT_NOT_FOUND.
    FESTLEGUNG: 404 ohne ``message`` ergibt INVALID_DATA_LAYOUT. §2 nennt nur den Fall mit message.
    Andere Status ergeben HTTP_UNEXPECTED (FESTLEGUNG, §2 nennt keinen Code dafür).
    """
    if status == 200:
        return
    if status == 404:
        doc = load_json(raw)
        if not (isinstance(doc, dict) and isinstance(doc.get("message"), str)):
            raise InvalidDataLayoutError("404 ohne message (FESTLEGUNG)")
        raise MeasurementNotFoundError()
    raise UnexpectedHttpStatusError(f"HTTP-Status {status}")
