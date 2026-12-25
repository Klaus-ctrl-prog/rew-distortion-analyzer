"""Mehrkurven-Bericht als Referenzvergleich (Festlegung Stufe 3a, docs/DECISIONS.md).

N Kurven werden gegen eine Referenz verglichen: N−1 Paarvergleiche mit der bestehenden
``compare_curves``. Titel erscheinen nicht im Bericht, nur UUIDs (Titel sind nur Anzeige, §3).
"""

from __future__ import annotations

from collections.abc import Sequence

from .analysis import analyze_curve
from .band_stats import band_statistics
from .compare import CurveComparison, compare_curves
from .identity import durable_identity
from .models import DistortionCurve, UserInput
from .report import comparison_report
from .validation.consistency import PROFILE_INCOMPLETE

HINWEIS = (
    "Differenzen zwischen Messungen sind keine physikalische Aussage über die Messkette. "
    "Die Auswertung belegt nur die Reproduktion der REW-Daten (Spezifikation §1)."
)

# Arbeitsannahme für NOISE_LIMITED, wie in den Analysetests (Spezifikation §6, §9 Nr. 7 OFFEN).
NOISE_THRESHOLD_DB = 20.0


def analyze_for_comparison(curve: DistortionCurve) -> DistortionCurve:
    """Analysiert eine Kurve aus der Dateiquelle (THD, Profil, Flags). Ohne diesen Schritt gäbe
    es kein ΔTHD.
    """
    return analyze_curve(curve.ref, curve.source, curve.points, UserInput(), NOISE_THRESHOLD_DB)


def profile_incomplete_freqs(comparison: CurveComparison) -> list[float]:
    """Frequenzen gemeinsamer Punkte, an denen H3 in S∩ fehlt (PROFILE_INCOMPLETE, Spezifikation
    §12.2). Aufsteigend, ohne Duplikate.
    """
    return sorted({
        pc.freq_hz for pc in comparison.points
        if pc.profile is not None and PROFILE_INCOMPLETE in pc.profile.flags
    })


def build_report(reference: DistortionCurve, others: Sequence[DistortionCurve]) -> dict:
    """Bericht über alle Referenzvergleiche in fester Reihenfolge."""
    comparisons = [(compare_curves(reference, other), other) for other in others]
    return {
        "reference_uuid": reference.ref.uuid,
        "reference_identity": durable_identity(reference, public=True),
        "reference_measurement_flags": list(reference.quality_flags),
        "hinweis": HINWEIS,
        "comparisons": [
            {
                **comparison_report(c),
                "second_identity": durable_identity(o, public=True),
                "second_measurement_flags": list(o.quality_flags),
                "bands": band_statistics(c),
                "profile_incomplete_freqs_hz": profile_incomplete_freqs(c),
            }
            for c, o in comparisons
        ],
    }


def _num(value: float | None) -> str:
    return "–" if value is None else f"{value:.4g}"


def _flags(flags: Sequence[str]) -> str:
    return ", ".join(flags) or "keine"


def _noise_line(comp: dict) -> str:
    """Berichtskopf je Vergleich nach Spezifikation §6.1, mit beiden Schwellen (N16)."""
    share = comp["share_noise_limited"]
    text = f"- NOISE_LIMITED: {comp['n_noise_limited']} von {comp['n_common_freqs']}"
    if share is not None:
        text += f" ({share:.1f} %)"
    return (
        f"{text}, Schwelle Referenz {_num(comp['first_noise_threshold_db'])} dB, "
        f"Vergleich {_num(comp['second_noise_threshold_db'])} dB"
    )


def to_markdown(report: dict) -> str:
    lines = [
        "# Vergleichsbericht",
        "",
        report["hinweis"],
        "",
        f"Referenz: `{report['reference_uuid']}` (Sitzungsschlüssel) · Daten-SHA-256 "
        f"`{report['reference_identity']['daten_sha256'][:16]}…`",
        "",
        f"Hinweise zur Referenzmessung: {_flags(report['reference_measurement_flags'])}",
        "",
    ]
    for comp in report["comparisons"]:
        lines += [
            f"## Vergleich mit `{comp['second_uuid']}`",
            "",
            f"- Daten-SHA-256 `{comp['second_identity']['daten_sha256'][:16]}…`",
            f"- gemeinsame Frequenzen: {comp['n_common_freqs']}",
            f"- Hinweise zu dieser Messung: {_flags(comp['second_measurement_flags'])}",
            f"- Hinweise zum Vergleich: {_flags(comp['flags'])}",
            _noise_line(comp),
            "- PROFILE_INCOMPLETE bei Frequenzen (Hz): "
            f"{', '.join(f'{f:g}' for f in comp['profile_incomplete_freqs_hz']) or 'keine'}",
            "",
            "| Band | n (THD) | ΔTHD Median (pp) | ΔTHD Max (pp) | Frequenz Max (Hz) | n (Hn) | "
            "ΔHn Median (dB) | ΔHn Max (dB) | Frequenz Max (Hz) |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for band in comp["bands"]:
            t, h = band["delta_thd_pp"], band["delta_hn_db"]
            lines.append(
                f"| {band['band']} | {t['n']} | {_num(t['median_abs'])} | {_num(t['max_abs'])} | "
                f"{_num(t['freq_at_max_hz'])} | {h['n']} | {_num(h['median_abs'])} | "
                f"{_num(h['max_abs'])} | "
                f"{_num(h['freq_at_max_hz'])} |"
            )
        lines.append("")
    return "\n".join(lines)
