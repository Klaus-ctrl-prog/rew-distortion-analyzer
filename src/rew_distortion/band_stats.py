"""Bandstatistik für Vergleiche (Festlegung Stufe 3a, docs/DECISIONS.md).

Bänder: 20–100 Hz, 100–500 Hz, 500–2000 Hz. Untere Grenze eingeschlossen, obere ausgeschlossen;
nur das letzte Band schließt 2000 Hz ein. Ausgewertet werden nur Differenzen aus den gelieferten
Werten: ΔTHD in Prozentpunkten auf S∩ (aus dem Profilvergleich) und ΔHn in dB je gemeinsamer
Harmonischer (dBFS-Werte). Angegeben werden Median und Maximum der Beträge sowie die Frequenz
des Maximums. Bei Gleichstand gilt die niedrigste Frequenz, weil die Punkte aufsteigend vorliegen.
Das ist ein Vergleich der Messungen untereinander, keine Aussage über die
physikalische Genauigkeit (Spezifikation §1).
"""

from __future__ import annotations

import statistics

from .compare import CurveComparison

BANDS: tuple[tuple[str, float, float], ...] = (
    ("20-100 Hz", 20.0, 100.0),
    ("100-500 Hz", 100.0, 500.0),
    ("500-2000 Hz", 500.0, 2000.0),
)
_TOP = BANDS[-1][2]


def band_of(freq_hz: float) -> str | None:
    """Name des Bandes einer Frequenz oder None, wenn sie außerhalb aller Bänder liegt."""
    for name, lo, hi in BANDS:
        if lo <= freq_hz < hi or (hi == _TOP and freq_hz == hi):
            return name
    return None


def _summary(values: list[tuple[float, float]]) -> dict:
    if not values:
        return {"n": 0, "median_abs": None, "max_abs": None, "freq_at_max_hz": None}
    magnitudes = [v for v, _ in values]
    max_value, max_freq = max(values, key=lambda t: t[0])
    return {
        "n": len(values),
        "median_abs": round(statistics.median(magnitudes), 6),
        "max_abs": round(max_value, 6),
        "freq_at_max_hz": max_freq,
    }


def band_statistics(comparison: CurveComparison) -> list[dict]:
    """Bandstatistik je Band für einen Paarvergleich."""
    thd: dict[str, list[tuple[float, float]]] = {name: [] for name, _, _ in BANDS}
    hn: dict[str, list[tuple[float, float]]] = {name: [] for name, _, _ in BANDS}
    for pc in comparison.points:
        band = band_of(pc.freq_hz)
        if band is None:
            continue
        if pc.profile is not None:
            delta = pc.profile.thd_pct_second - pc.profile.thd_pct_first
            thd[band].append((abs(delta), pc.freq_hz))
        common = set(pc.first.harmonics_dbfs) & set(pc.second.harmonics_dbfs)
        for n in sorted(common):
            delta = pc.second.harmonics_dbfs[n] - pc.first.harmonics_dbfs[n]
            hn[band].append((abs(delta), pc.freq_hz))
    return [
        {"band": name, "delta_thd_pp": _summary(thd[name]), "delta_hn_db": _summary(hn[name])}
        for name, _, _ in BANDS
    ]
