"""Gemeinsame Assembly für Stufe 2a und 2b (FESTLEGUNG): fünf ``RawResponse`` → ``DistortionCurve``.

Nutzt ausschließlich die bestehenden Parser. Prüfreihenfolge: zuerst die Strukturprüfung der festen
Pfade (INVALID_DATA_LAYOUT), dann Parser-Fehler, danach der
UUID-Abgleich (Summary, Liste, Endpunktpfade), weil dieser die geparste Summary braucht.
"""

from __future__ import annotations

from collections.abc import Mapping

from ..exceptions import InvalidDataLayoutError, UuidMismatchError
from ..models import DistortionCurve
from ..parsers.distortion import combine_units, parse_distortion
from ..parsers.measurements import parse_measurement_list, parse_summary
from ..parsers.version import parse_version
from ..provenance import RawResponse

# Rollen der fünf Antworten einer Messung (§3 SourceInfo).
ROLES = ("version", "measurement_list", "summary", "distortion_dbfs", "distortion_pct")
# Abfrageparameter der Gegenprobe (§2, FESTLEGUNG Stufe 1).
PPO = 3


def _path_only(request_path: str) -> str:
    return request_path.split("?", 1)[0]


def assemble_measurement(
    responses: Mapping[str, RawResponse], *, uuid: str, ppo: int = PPO
) -> DistortionCurve:
    """Baut die Kurve einer Messung. ``uuid`` ist die beanspruchte Identität (z. B. aus dem
    Manifest).
    """
    if set(responses) != set(ROLES) or not all(
        isinstance(r, RawResponse) for r in responses.values()
    ):
        raise InvalidDataLayoutError()
    # Festlegung (Spezifikation §2): feste Endpunkte für Version und Messungsliste; kein UUID-Bezug.
    if _path_only(responses["version"].request_path) != "/version":
        raise InvalidDataLayoutError()
    if _path_only(responses["measurement_list"].request_path) != "/measurements":
        raise InvalidDataLayoutError()

    api_version = parse_version(responses["version"].raw_bytes)
    index = parse_measurement_list(responses["measurement_list"].raw_bytes)
    ref, source = parse_summary(
        responses["summary"],
        raw_version=responses["version"],
        raw_measurement_list=responses["measurement_list"],
        raw_distortion_dbfs=responses["distortion_dbfs"],
        raw_distortion_pct=responses["distortion_pct"],
        api_version=api_version,
        ppo=ppo,
    )
    dbfs = parse_distortion(responses["distortion_dbfs"].raw_bytes, "dBFS")
    pct = parse_distortion(responses["distortion_pct"].raw_bytes, "percent")
    points = combine_units(dbfs, pct)

    # UUID-Abgleich nach den Parsern: Summary-UUID, Listeneintrag und Endpunktpfade.
    listed = {entry.uuid for entry in index.values()}
    if ref.uuid != uuid or uuid not in listed:
        raise UuidMismatchError()
    if _path_only(responses["summary"].request_path) != f"/measurements/{uuid}":
        raise UuidMismatchError()
    for role in ("distortion_dbfs", "distortion_pct"):
        if _path_only(responses[role].request_path) != f"/measurements/{uuid}/distortion":
            raise UuidMismatchError()

    return DistortionCurve(ref=ref, source=source, points=points)
