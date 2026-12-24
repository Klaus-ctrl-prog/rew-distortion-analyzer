"""Parser für ``GET /measurements`` und die Summary einer Messung (Spezifikation 1.3, §2, §3).

- Die Liste ist eine Map ``Index → MeasurementSummary``. Verwendet wird nur ``uuid``.
- ``containingFilePath`` wird nie gelesen oder gespeichert.
- Pflichtfelder der Summary: fehlend → INVALID_DATA_LAYOUT, nicht endliche Zahl → INVALID_VALUE.
  Die Spezifikation nennt diese Zuordnung für die Summary nicht; Festlegung dieser Implementierung.
"""

from __future__ import annotations

import dataclasses
import re

from ..exceptions import InvalidDataLayoutError, InvalidValueError
from ..models import MeasurementRef, SourceInfo
from ..provenance import RawResponse
from . import is_finite_number, load_json, optional_number, optional_string

_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_INDEX = re.compile(r"[0-9]+")


def _str_field(m: dict, key: str) -> str:
    v = m.get(key)
    if not isinstance(v, str) or not v:
        raise InvalidDataLayoutError(f"Pflichtfeld {key} fehlt oder ist kein String")
    return v


def _num_field(m: dict, key: str) -> float:
    if key not in m:
        raise InvalidDataLayoutError(f"Pflichtfeld {key} fehlt")
    v = m[key]
    if not is_finite_number(v):
        raise InvalidValueError(f"{key} ist keine endliche Zahl")
    return float(v)


def parse_measurement_list(raw: bytes) -> dict[str, MeasurementRef]:
    """Map Index → MeasurementRef. Doppelte UUIDs sind ein Strukturfehler."""
    doc = load_json(raw)
    if not isinstance(doc, dict):
        raise InvalidDataLayoutError("/measurements: kein JSON-Objekt")
    out: dict[str, MeasurementRef] = {}
    seen: set[str] = set()
    for key, m in doc.items():
        if not _INDEX.fullmatch(key):
            raise InvalidDataLayoutError("/measurements: Schlüssel ist kein Index")
        if not isinstance(m, dict):
            raise InvalidDataLayoutError("/measurements: Eintrag ist kein Objekt")
        uuid = _str_field(m, "uuid")
        if not _UUID.fullmatch(uuid):
            raise InvalidDataLayoutError("/measurements: uuid hat ein ungültiges Format")
        if uuid in seen:
            raise InvalidDataLayoutError("/measurements: doppelte UUID")
        seen.add(uuid)
        out[key] = MeasurementRef(uuid=uuid, title=_str_field(m, "title"))
    return out


def parse_summary(
    summary: RawResponse,
    *,
    raw_version: RawResponse,
    raw_measurement_list: RawResponse,
    raw_distortion_dbfs: RawResponse,
    raw_distortion_pct: RawResponse,
    api_version: str,
    ppo: int,
) -> tuple[MeasurementRef, SourceInfo]:
    """Summary einer Messung mit allen fünf Provenienzverweisen (§3)."""
    doc = load_json(summary.raw_bytes)
    if not isinstance(doc, dict):
        raise InvalidDataLayoutError("Summary: kein JSON-Objekt")
    uuid = _str_field(doc, "uuid")
    if not _UUID.fullmatch(uuid):
        raise InvalidDataLayoutError("Summary: uuid hat ein ungültiges Format")
    ref = MeasurementRef(uuid=uuid, title=_str_field(doc, "title"))
    info = SourceInfo(
        raw_version=raw_version,
        raw_measurement_list=raw_measurement_list,
        raw_summary=summary,
        raw_distortion_dbfs=raw_distortion_dbfs,
        raw_distortion_pct=raw_distortion_pct,
        api_version=api_version,
        rew_version=_str_field(doc, "rewVersion"),
        sample_rate=_num_field(doc, "sampleRate"),
        start_freq=_num_field(doc, "startFreq"),
        end_freq=_num_field(doc, "endFreq"),
        date=_str_field(doc, "date"),
        ppo=ppo,
        mic_cal_path=optional_string(doc, "micCalPath"),
        soundcard_cal_path=optional_string(doc, "soundcardCalPath"),
        spl_offset_db=optional_number(doc, "splOffsetdB"),
        timing_reference=optional_string(doc, "timingReference"),
        signal_to_noise_db=optional_number(doc, "signalToNoisedB"),
    )
    # N19 (Runde 4-Entscheidung 3): nicht endliche optionale Werte sind Platzhalter (NaN/Infinity
    # aus REW).
    placeholders = tuple(
        name for name in ("spl_offset_db", "signal_to_noise_db")
        if getattr(info, name) is not None and not is_finite_number(getattr(info, name))
    )
    info = dataclasses.replace(info, placeholder_fields=placeholders)
    return ref, info
