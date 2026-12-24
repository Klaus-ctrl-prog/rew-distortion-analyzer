"""Unveränderliche Datenmodelle gemäß Spezifikation 1.3, §3 und §5.3.

Kalibrierpfade werden gespeichert, aber nie im ``repr`` ausgegeben.
``containingFilePath`` wird nicht übernommen.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Mapping
from urllib.parse import parse_qsl, urlsplit

from .exceptions import InvalidDataLayoutError, InvalidValueError
from .numeric import is_finite_number, require_finite
from .provenance import RawResponse

# Kanonische ppo-Ganzzahl: keine Vorzeichen, keine führenden Nullen, keine Dezimalstellen.
_PPO_CANONICAL = re.compile(r"[1-9][0-9]*")


def _ppo_query_values(request_path: str) -> list[str]:
    """Alle Werte des Query-Parameters ``ppo`` (Name case-insensitiv, URL-Kodierung dekodiert)."""
    try:
        query = urlsplit(request_path).query
    except ValueError:  # z. B. ungültige IPv6-Notation im Pfad
        raise InvalidValueError(
            "ppo passt nicht zum Abfrageparameter der Distortion-Antwort"
        ) from None
    return [
        value
        for name, value in parse_qsl(query, keep_blank_values=True)
        if name.casefold() == "ppo"
    ]


def _as_float_or_nonfinite(value: object, name: str) -> float:
    """Zahl als float; nicht endliche Werte bleiben erhalten, übergroße Ganzzahlen werden zu ±inf
    (N12).
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} muss eine Zahl sein")
    try:
        return float(value)
    except OverflowError:
        return math.inf if value > 0 else -math.inf


@dataclass(frozen=True)
class MeasurementRef:
    """``uuid`` ist der Zugriffsschlüssel **dieser Abrufsitzung** und adressiert innerhalb der
    Sitzung eindeutig.

    Dauerhafte Identität über Sitzungen hinweg: ``identity.durable_identity`` (Daten-SHA-256 +
    Merkmale),
    FESTLEGUNG 13.12.2026. ``title`` und ``notes`` dienen nur der Anzeige (§3).
    """

    uuid: str
    title: str
    notes: str | None = None


@dataclass(frozen=True)
class SourceInfo:
    """Provenienz der Messung (§3). Fünf Verweise auf ``RawResponse`` sind Pflicht."""

    raw_version: RawResponse
    raw_measurement_list: RawResponse
    raw_summary: RawResponse
    raw_distortion_dbfs: RawResponse
    raw_distortion_pct: RawResponse
    api_version: str
    rew_version: str
    sample_rate: float
    start_freq: float
    end_freq: float
    date: str
    ppo: int
    mic_cal_path: str | None = field(default=None, repr=False)
    soundcard_cal_path: str | None = field(default=None, repr=False)
    spl_offset_db: float | None = None
    timing_reference: str | None = None
    signal_to_noise_db: float | None = None
    # Felder, die Platzhalter sind (nicht aus REW). Der Bericht markiert sie (Runde 3).
    placeholder_fields: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in (
            "raw_version",
            "raw_measurement_list",
            "raw_summary",
            "raw_distortion_dbfs",
            "raw_distortion_pct",
        ):
            if not isinstance(getattr(self, name), RawResponse):
                raise TypeError(f"{name} muss eine RawResponse sein")
        # N12: Pflichtzahlen müssen endlich und darstellbar sein; optionale Offsets dürfen nicht
        # endlich sein
        # (NO_CALIBRATION, §6), übergroße Ganzzahlen werden zu ±inf normalisiert.
        for name in ("sample_rate", "start_freq", "end_freq"):
            object.__setattr__(self, name, require_finite(getattr(self, name), name))
        for name in ("spl_offset_db", "signal_to_noise_db"):
            value = getattr(self, name)
            if value is not None:
                object.__setattr__(self, name, _as_float_or_nonfinite(value, name))
        if isinstance(self.ppo, bool) or not isinstance(self.ppo, int) or self.ppo <= 0:
            raise InvalidValueError("ppo muss eine positive ganze Zahl sein")
        try:
            ppo_text = str(self.ppo)
        except ValueError:  # Python-Grenze für int→str bei sehr großen Zahlen
            raise InvalidValueError("ppo ist außerhalb des zulässigen Bereichs") from None
        # FESTLEGUNG (N6): ppo muss mit dem Abfrageparameter der beiden Distortion-Antworten
        # übereinstimmen.
        for raw in (self.raw_distortion_dbfs, self.raw_distortion_pct):
            values = _ppo_query_values(raw.request_path)
            # Genau ein ppo-Parameter, kanonisch geschrieben und gleich dem ppo der Quelle
            # (String-Vergleich, kein int()).
            if (
                len(values) != 1
                or _PPO_CANONICAL.fullmatch(values[0]) is None
                or values[0] != ppo_text
            ):
                raise InvalidValueError(
                    "ppo passt nicht zum Abfrageparameter der Distortion-Antwort"
                )


@dataclass(frozen=True)
class UserInput:
    """Eingaben des Nutzers bzw. Projektleiters, nicht aus REW (§3, FESTLEGUNG)."""

    spl_calibration_confirmed: bool = False


@dataclass(frozen=True)
class HarmonicProfile:
    """Harmonischenprofil (§5.3). Anteile, even, odd und H2_H3_db sind None bei
    PROFILE_INCOMPLETE.
    """

    harmonic_set: frozenset[int]
    amplitudes: Mapping[int, float] = field(repr=False)
    power: float
    shares: Mapping[int, float] | None
    even: float | None
    odd: float | None
    h2_h3_db: float | None
    flags: tuple[str, ...]


@dataclass(frozen=True)
class DistortionPoint:
    """Eine Frequenzzeile (§3).

    ``harmonics_dbfs`` und ``rew_harmonics_pct`` enthalten nur die gelieferten n (S = {2..k}).
    Fehlende Harmonische sind „nicht gemessen“, nicht 0 (§4 Regel 3).
    ``thd_pct``, ``thd_harmonic_count``, ``profile``, ``quality_flags`` und ``diagnostics``
    setzt ``analysis.analyze_point``; vorher sind sie leer.
    """

    freq_hz: float
    fund_dbfs: float
    noise_dbfs: float
    rew_thd_pct: float
    rew_noise_pct: float
    rew_thd_dbfs_raw: float
    harmonics_dbfs: Mapping[int, float] = field(default_factory=dict)
    rew_harmonics_pct: Mapping[int, float] = field(default_factory=dict)
    thd_pct: float | None = None
    thd_harmonic_count: int | None = None
    profile: HarmonicProfile | None = None
    quality_flags: tuple[str, ...] = ()
    diagnostics: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not is_finite_number(self.freq_hz) or self.freq_hz <= 0:
            raise InvalidValueError("freq_hz muss endlich und > 0 sein")
        for name in ("fund_dbfs", "noise_dbfs", "rew_thd_pct", "rew_noise_pct", "rew_thd_dbfs_raw"):
            if not is_finite_number(getattr(self, name)):
                raise InvalidValueError(f"{name} ist nicht endlich")
        for v in list(self.harmonics_dbfs.values()) + list(self.rew_harmonics_pct.values()):
            if not is_finite_number(v):
                raise InvalidValueError("Harmonischer Wert ist nicht endlich")
        if set(self.harmonics_dbfs) != set(self.rew_harmonics_pct):
            raise InvalidDataLayoutError("Harmonische in dBFS und Prozent stimmen nicht überein")
        n = sorted(self.harmonics_dbfs)
        if n != list(range(2, 2 + len(n))) or len(n) > 8:
            raise InvalidDataLayoutError("Harmonischenmenge ist nicht {2..k} mit k <= 9")

    @property
    def has_harmonics(self) -> bool:
        """False bei ``NO_HARMONICS`` (Zeilenlänge 4, §5.2)."""
        return len(self.harmonics_dbfs) > 0


@dataclass(frozen=True)
class DistortionCurve:
    """Eine Messung als Kurve (§3). Frequenzen streng steigend. Messungsflags stehen in
    ``quality_flags``.
    """

    ref: MeasurementRef
    source: SourceInfo
    points: tuple[DistortionPoint, ...]
    quality_flags: tuple[str, ...] = ()
    # Verwendete NOISE_LIMITED-Schwelle (OFFEN, §9 Nr. 7); wird im Bericht ausgegeben.
    noise_threshold_db: float | None = None

    def __post_init__(self) -> None:
        if not self.points:
            raise InvalidDataLayoutError("Kurve ohne Punkte")
        freqs = [p.freq_hz for p in self.points]
        if any(a >= b for a, b in zip(freqs, freqs[1:], strict=False)):
            raise InvalidValueError("Frequenzen müssen streng steigen")

    @property
    def uuid(self) -> str:
        return self.ref.uuid
