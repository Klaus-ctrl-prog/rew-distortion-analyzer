"""Parser für ``GET /version`` (Spezifikation 1.3, §2; doc.json ``APIResponse``).

Dokumentiert: ``message`` (string) und ``validValues`` (array of string, optional).
FESTLEGUNG dieser Implementierung, nicht in der Spezifikation genannt, Freigabe ausstehend:
nicht dokumentierte Felder führen zu INVALID_DATA_LAYOUT. Folge: ein neues Feld einer Beta-API
(§9 Nr. 21) bricht den Import ab, bis diese Festlegung geprüft ist.
"""

from __future__ import annotations

from ..exceptions import InvalidDataLayoutError
from . import load_json

_ALLOWED = {"message", "validValues"}


def parse_version(raw: bytes) -> str:
    """Liefert den Versionstext aus ``message``."""
    doc = load_json(raw)
    if not isinstance(doc, dict):
        raise InvalidDataLayoutError("/version: kein JSON-Objekt")
    if set(doc) - _ALLOWED:
        raise InvalidDataLayoutError("/version: nicht dokumentierte Felder")
    message = doc.get("message")
    if not isinstance(message, str):
        raise InvalidDataLayoutError("/version: message fehlt oder ist kein String")
    if "validValues" in doc:
        vv = doc["validValues"]
        if not (isinstance(vv, list) and all(isinstance(x, str) for x in vv)):
            raise InvalidDataLayoutError("/version: validValues ist kein Array von Strings")
    return message
