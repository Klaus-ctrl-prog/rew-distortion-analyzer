"""Qualitätsregeln gemäß Spezifikation 1.3, §5.2 und §6.

Wirkungsarten (§6): Wertunterdrückung, Vergleichseingrenzung, Hinweis.
Keine Regel ändert einen Messwert.

OFFEN (§6, §9 Nr. 7): Die 20-dB-Schwelle von NOISE_LIMITED ist eine Arbeitsannahme. Sie wird
nicht festgelegt, sondern muss der Aufrufer ausdrücklich übergeben (kein Standardwert).
"""

from __future__ import annotations

import re

from ..models import DistortionCurve, DistortionPoint, SourceInfo, UserInput
from ..numeric import is_finite_number
from ..validation.consistency import (
    HARMONIC_SET_MISMATCH,
    PROFILE_INCOMPLETE,
    REW_THD_DBFS_INCONSISTENT,
    REW_THD_INCONSISTENT,
    rew_thd_dbfs_inconsistent,
    rew_thd_inconsistent,
)

# Punktebene
NO_HARMONICS = "NO_HARMONICS"
NOISE_LIMITED = "NOISE_LIMITED"
HARMONIC_BELOW_NOISE = "HARMONIC_BELOW_NOISE"
# Messungsebene
NO_CALIBRATION = "NO_CALIBRATION"
CALIBRATION_UNCONFIRMED = "CALIBRATION_UNCONFIRMED"
PPO_UNVERIFIED = "PPO_UNVERIFIED"
REW_PRE_540 = "REW_PRE_540"
REW_VERSION_UNKNOWN = "REW_VERSION_UNKNOWN"
DUPLICATE_TITLE = "DUPLICATE_TITLE"
# Vergleichsebene
GRID_MISMATCH = "GRID_MISMATCH"
VERSION_MIX = "VERSION_MIX"

NO_CAL_FILE = "No cal file"


def noise_limited(point: DistortionPoint, noise_threshold_db: float) -> bool:
    """NOISE_LIMITED: noise_dbfs >= fund_dbfs − Schwelle (§6). Schwelle OFFEN, Pflichtparameter."""
    if isinstance(noise_threshold_db, bool) or not isinstance(noise_threshold_db, (int, float)):
        raise TypeError(
            "noise_threshold_db muss eine Zahl sein (Schwelle OFFEN, kein Standardwert)"
        )
    if not is_finite_number(noise_threshold_db):
        raise ValueError("noise_threshold_db muss endlich sein")
    return point.noise_dbfs >= point.fund_dbfs - noise_threshold_db


def harmonics_below_noise(point: DistortionPoint) -> tuple[int, ...]:
    """HARMONIC_BELOW_NOISE: Harmonische n mit Hn_dbfs <= noise_dbfs (§6). Nur Hinweis."""
    return tuple(n for n, h in sorted(point.harmonics_dbfs.items()) if h <= point.noise_dbfs)


def point_flags(point: DistortionPoint, noise_threshold_db: float) -> tuple[str, ...]:
    """Punktebene in fester Reihenfolge.

    PROFILE_INCOMPLETE steht hier, weil das Profil auf dem Punkt ausgegeben wird (§7, §6 Ebene
    Punkt).
    """
    flags: list[str] = []
    if not point.has_harmonics:
        flags.append(NO_HARMONICS)
    if noise_limited(point, noise_threshold_db):
        flags.append(NOISE_LIMITED)
    if harmonics_below_noise(point):
        flags.append(HARMONIC_BELOW_NOISE)
    if point.has_harmonics and 3 not in point.harmonics_dbfs:
        flags.append(PROFILE_INCOMPLETE)
    if rew_thd_inconsistent(point):
        flags.append(REW_THD_INCONSISTENT)
    if rew_thd_dbfs_inconsistent(point):
        flags.append(REW_THD_DBFS_INCONSISTENT)
    return tuple(flags)


# Belegte Schreibweisen: "V5.20.13", "V5.40 beta 115" (Summary-Feld rewVersion).
_REW_VERSION = re.compile(r"V?(\d+)\.(\d+)(?:\.\d+)?(?: (?:beta|Beta) \d+)?")


def rew_version_major_minor(rew_version: object) -> tuple[int, int] | None:
    """(Major, Minor) bei belegter Schreibweise, sonst None (fehlend oder unbekannt)."""
    m = _REW_VERSION.fullmatch(rew_version) if isinstance(rew_version, str) else None
    return None if m is None else (int(m.group(1)), int(m.group(2)))


def rew_version_at_least_540(rew_version: object) -> bool:
    """True nur bei erkennbarer Version ≥ 5.40. Unbekannte Schreibweise gilt als nicht belegt
    (fail-closed).
    """
    version = rew_version_major_minor(rew_version)
    return version is not None and version >= (5, 40)


def measurement_flags(source: SourceInfo, user_input: UserInput) -> tuple[str, ...]:
    """Messungsebene: Kalibrierung, ppo.

    NO_CALIBRATION: mic_cal_path fehlt oder ist „No cal file“, oder spl_offset_db fehlt bzw. ist
    nicht endlich.
    CALIBRATION_UNCONFIRMED: kein NO_CALIBRATION, aber spl_calibration_confirmed ist false.
    PPO_UNVERIFIED: Abfrage mit ppo ≠ 3.
    REW_PRE_540: rew_version ist erkennbar älter als 5.40 (§14.3, Version 1.5).
    REW_VERSION_UNKNOWN: rew_version fehlt oder hat eine unbekannte Schreibweise; 5.40 ist dann
    nicht belegt (fail-closed, gleiche Wirkung wie REW_PRE_540, aber ehrlich benannt).
    """
    flags: list[str] = []
    offset = source.spl_offset_db
    if (
        source.mic_cal_path is None
        or source.mic_cal_path == NO_CAL_FILE
        or offset is None
        or not is_finite_number(offset)
    ):
        flags.append(NO_CALIBRATION)
    elif not user_input.spl_calibration_confirmed:
        flags.append(CALIBRATION_UNCONFIRMED)
    if source.ppo != 3:
        flags.append(PPO_UNVERIFIED)
    version = rew_version_major_minor(source.rew_version)
    if version is None:
        flags.append(REW_VERSION_UNKNOWN)
    elif version < (5, 40):
        flags.append(REW_PRE_540)
    return tuple(flags)


def spl_output_allowed(measurement_flags_: tuple[str, ...]) -> bool:
    """SPL wird nur ausgegeben, ohne NO_CALIBRATION und ohne CALIBRATION_UNCONFIRMED (§6)."""
    return (
        NO_CALIBRATION not in measurement_flags_
        and CALIBRATION_UNCONFIRMED not in measurement_flags_
    )


def noise_limited_share(points: tuple[DistortionPoint, ...]) -> tuple[int, float]:
    """(Anzahl, Anteil in %) mit einer Nachkommastelle, Nenner = alle Punkte inkl. NO_HARMONICS
    (§6.1).
    """
    n = sum(NOISE_LIMITED in p.quality_flags for p in points)
    return n, round(100 * n / len(points), 1)


def comparison_grid_flags(first: DistortionCurve, second: DistortionCurve) -> tuple[str, ...]:
    """Vergleichsebene: GRID_MISMATCH bei unterschiedlichem Frequenzraster, VERSION_MIX bei
    verschiedenen REW-Versionen.
    """
    flags: list[str] = []
    if tuple(p.freq_hz for p in first.points) != tuple(p.freq_hz for p in second.points):
        flags.append(GRID_MISMATCH)
    if first.source.rew_version != second.source.rew_version:
        flags.append(VERSION_MIX)
    return tuple(flags)


def harmonic_set_mismatch_at(first: DistortionPoint, second: DistortionPoint) -> bool:
    """HARMONIC_SET_MISMATCH am gemeinsamen Punkt: verschiedene Harmonischenmengen."""
    return set(first.harmonics_dbfs) != set(second.harmonics_dbfs)


__all__ = [
    "NO_HARMONICS",
    "NOISE_LIMITED",
    "HARMONIC_BELOW_NOISE",
    "PROFILE_INCOMPLETE",
    "NO_CALIBRATION",
    "CALIBRATION_UNCONFIRMED",
    "PPO_UNVERIFIED",
    "REW_PRE_540",
    "REW_VERSION_UNKNOWN",
    "DUPLICATE_TITLE",
    "GRID_MISMATCH",
    "VERSION_MIX",
    "HARMONIC_SET_MISMATCH",
]
