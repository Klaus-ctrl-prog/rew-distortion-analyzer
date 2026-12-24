"""Analyse (Spezifikation 1.3, §5, §7): Punkte und Kurven ausfüllen, Qualität setzen.

Reihenfolge gemäß §7: Qualität vor jeder Analyse. Hinweise werden aus den unveränderten Rohwerten
bestimmt; danach werden abgeleitete Größen gesetzt. Keine Hinweise ändern Werte.
Nicht darstellbare eigene Analysewerte führen zu INVALID_VALUE (N2). Eine nicht berechenbare
Diagnose wird nur gekennzeichnet (N11).
"""

from __future__ import annotations

import dataclasses

from .models import DistortionCurve, DistortionPoint, MeasurementRef, SourceInfo, UserInput
from .quality.rules import measurement_flags, point_flags, spl_output_allowed
from .validation.consistency import (
    HN_REW_ZERO,
    NOISE_REW_ZERO,
    THD_DIAG_BETWEEN_B_AND_2B,
    THD_REW_ZERO_WITH_HARMONICS,
    amplitude,
    fund_spl,
    harmonic_profile,
    hn_zero_with_harmonics,
    noise_rew_zero,
    thd_between_b_and_2b,
    thd_pct_from_amplitudes,
    thd_zero_with_harmonics,
)


def analyze_point(point: DistortionPoint, noise_threshold_db: float) -> DistortionPoint:
    """Setzt thd_pct, thd_harmonic_count, profile, quality_flags und diagnostics."""
    flags = point_flags(point, noise_threshold_db)
    diagnostics: list[str] = []
    if thd_between_b_and_2b(point):
        diagnostics.append(THD_DIAG_BETWEEN_B_AND_2B)
    if thd_zero_with_harmonics(point):
        diagnostics.append(THD_REW_ZERO_WITH_HARMONICS)
    if hn_zero_with_harmonics(point):
        diagnostics.append(HN_REW_ZERO)
    if noise_rew_zero(point):
        diagnostics.append(NOISE_REW_ZERO)
    if point.has_harmonics:
        amps = {n: amplitude(h, point.fund_dbfs) for n, h in point.harmonics_dbfs.items()}
        thd = thd_pct_from_amplitudes(amps)
        count = len(amps)
    else:
        thd = None
        count = 0
    return dataclasses.replace(
        point,
        thd_pct=thd,
        thd_harmonic_count=count,
        profile=harmonic_profile(point),
        quality_flags=flags,
        diagnostics=tuple(diagnostics),
    )


def analyze_curve(
    ref: MeasurementRef,
    source: SourceInfo,
    raw_points: tuple[DistortionPoint, ...],
    user_input: UserInput,
    noise_threshold_db: float,
) -> DistortionCurve:
    """Kurve mit Messungsflags (Kalibrierung, ppo), verwendeter Schwelle und analysierten
    Punkten.
    """
    points = tuple(analyze_point(p, noise_threshold_db) for p in raw_points)
    return DistortionCurve(
        ref=ref,
        source=source,
        points=points,
        quality_flags=measurement_flags(source, user_input),
        noise_threshold_db=noise_threshold_db,
    )


def spl_values(curve: DistortionCurve) -> tuple[float, ...] | None:
    """SPL je Punkt. None, wenn die Ausgabe unterdrückt ist (§6).

    Ausgegeben wird nur ohne NO_CALIBRATION und ohne CALIBRATION_UNCONFIRMED.
    """
    if not spl_output_allowed(curve.quality_flags):
        return None
    offset = curve.source.spl_offset_db
    if offset is None:
        return None
    return tuple(fund_spl(p.fund_dbfs, offset) for p in curve.points)
