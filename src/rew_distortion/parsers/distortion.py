"""Parser für ``GET /measurements/{uuid}/distortion`` (Spezifikation 1.3, §2, §4).

Prüfreihenfolge:
  Regel 1: ``type`` muss exakt ``THD vs frequency with stimulus sine sweep`` sein
  (UNSUPPORTED_TYPE).
  Regel 2: ``columnHeaders`` muss wörtlich §2.1 entsprechen (UNEXPECTED_HEADERS).
  Regel 3: Zeilen mit 4 bis 12 endlichen Zahlen; Positionszuordnung (INVALID_DATA_LAYOUT /
  INVALID_VALUE).
  Regel 3a: freq_hz > 0 (INVALID_VALUE).
  Regel 3b: bei unit=percent: THD, Noise und H2..H9 >= 0 (INVALID_VALUE); Fundamental (dB)
  ausgenommen.
  Regel 4: Frequenzen streng steigend; dBFS- und Prozentabfrage mit exakt gleichen Frequenzen und
           Zeilenlängen (UNIT_MISMATCH).
  Regel 5: ``measurement`` wird weder verlangt noch geprüft noch zur Zuordnung verwendet.

OFFEN: Für nicht streng steigende Frequenzen nennt die Spezifikation keinen Code. Verwendet wird
INVALID_VALUE; diese Zuordnung ist nicht festgelegt.

FESTLEGUNG (N4): Ein Antwortdokument ohne Objekt bzw. ohne Schlüssel ``type`` ergibt
INVALID_DATA_LAYOUT. Regel 1 nennt nur den Fall eines vorhandenen, abweichenden Typs
(UNSUPPORTED_TYPE). Beide Fälle bleiben unterscheidbar.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..exceptions import (
    InvalidDataLayoutError,
    InvalidValueError,
    UnexpectedHeadersError,
    UnitMismatchError,
    UnsupportedTypeError,
)
from ..models import DistortionPoint
from . import is_finite_number, load_json

TYPE = "THD vs frequency with stimulus sine sweep"
_HARM = [f"H{n}" for n in range(2, 10)]
HEADERS = {
    "dBFS": ("Freq (Hz)", "Fundamental (dBFS)", "THD (dBFS)", "Noise (dBFS)")
    + tuple(f"{h} (dBFS)" for h in _HARM),
    "percent": ("Freq (Hz)", "Fundamental (dB)", "THD (%)", "Noise (%)")
    + tuple(f"{h} (%)" for h in _HARM),
    # Stufe 3d (live_check): Gegenprobe mit unit=dBr; Kopfzeile live belegt (REW 5.40 Beta 154,
    # 04.12.2026).
    "dBr": ("Freq (Hz)", "Fundamental (dB)", "THD (dBr)", "Noise (dBr)")
    + tuple(f"{h} (dBr)" for h in _HARM),
}


@dataclass(frozen=True)
class DistortionTable:
    """Geparste Zeilen einer Abfrage. Werte als float, Reihenfolge wie in der Antwort."""

    unit: str
    rows: tuple[tuple[float, ...], ...]

    @property
    def freqs(self) -> tuple[float, ...]:
        return tuple(r[0] for r in self.rows)


def parse_distortion(raw: bytes, unit: str) -> DistortionTable:
    """Parst eine Distortion-Antwort für ``unit`` ('dBFS', 'percent' oder 'dBr')."""
    if unit not in HEADERS:
        raise ValueError("unit muss 'dBFS', 'percent' oder 'dBr' sein")
    doc = load_json(raw)
    if not isinstance(doc, dict) or "type" not in doc:
        raise InvalidDataLayoutError("Distortion: kein Objekt mit type")
    if doc["type"] != TYPE:
        raise UnsupportedTypeError()
    if doc.get("columnHeaders") != list(HEADERS[unit]):
        raise UnexpectedHeadersError()
    if "data" not in doc:
        raise InvalidDataLayoutError("Distortion: data fehlt")
    data = doc["data"]
    if not isinstance(data, list) or not data or not all(isinstance(r, list) for r in data):
        raise InvalidDataLayoutError("data ist kein Zeilen-Array")

    rows: list[tuple[float, ...]] = []
    for r in data:
        if unit == "dBr":
            # BESTÄTIGT (live, 04.12.2026): Ohne Harmonische liefert REW bei dBr nur [freq, fund,
            # noise];
            # eine THD in dB gibt es dann nicht. Eine Zeile mit THD, aber ohne Harmonische ist
            # ungültig.
            if not (len(r) == 3 or 5 <= len(r) <= 12):
                raise InvalidDataLayoutError("Zeilenlänge außerhalb 3 bzw. 5..12 (dBr)")
        elif not 4 <= len(r) <= 12:
            raise InvalidDataLayoutError("Zeilenlänge außerhalb 4..12")
        if not all(is_finite_number(x) for x in r):
            raise InvalidValueError("nicht endlicher oder ungültiger Zahlenwert")
        if r[0] <= 0:
            raise InvalidValueError("freq_hz muss > 0 sein")
        if unit == "percent" and any(x < 0 for x in r[2:]):
            raise InvalidValueError("negativer Prozentwert")
        rows.append(tuple(float(x) for x in r))

    freqs = [r[0] for r in rows]
    if any(a >= b for a, b in zip(freqs, freqs[1:], strict=False)):
        raise InvalidValueError("Frequenzen nicht streng steigend (Code OFFEN, siehe Modulkopf)")
    return DistortionTable(unit=unit, rows=tuple(rows))


def combine_units(dbfs: DistortionTable, pct: DistortionTable) -> tuple[DistortionPoint, ...]:
    """Führt beide Abfragen zu Rohpunkten zusammen (§3, §4 Regel 4).

    Frequenzen müssen exakt gleich sein, Zeilenlängen identisch (sonst UNIT_MISMATCH).
    Harmonische werden positionsweise zugeordnet; fehlende am Zeilenende bleiben leer (nicht 0).
    """
    if dbfs.unit != "dBFS" or pct.unit != "percent":
        raise ValueError("combine_units erwartet ('dBFS', 'percent')")
    if dbfs.freqs != pct.freqs or [len(r) for r in dbfs.rows] != [len(r) for r in pct.rows]:
        raise UnitMismatchError()
    points = []
    for d, p in zip(dbfs.rows, pct.rows, strict=False):
        points.append(
            DistortionPoint(
                freq_hz=d[0],
                fund_dbfs=d[1],
                rew_thd_dbfs_raw=d[2],
                noise_dbfs=d[3],
                harmonics_dbfs={
                    n: v for n, v in zip(range(2, 2 + len(d) - 4), d[4:], strict=False)
                },
                rew_thd_pct=p[2],
                rew_noise_pct=p[3],
                rew_harmonics_pct={
                    n: v for n, v in zip(range(2, 2 + len(p) - 4), p[4:], strict=False)
                },
            )
        )
    return tuple(points)
