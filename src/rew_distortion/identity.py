"""Dauerhafte Identität einer Messung (FESTLEGUNG Projektleiter, 13.12.2026).

REW-UUIDs sind ausschließlich sitzungsgebundene Zugriffsschlüssel: REW vergibt beim Laden einer
``.mdat`` ohne gespeicherte UUID (z. B. REW 5.20) jedes Mal eine neue, und kopierte Dateien tragen
gleiche UUIDs. Ein Bericht weist deshalb neben der UUID eine sitzungsunabhängige Identität aus:

- ``daten_sha256``: SHA-256 über die SHA-256 der beiden Distortion-Rohantworten (dBFS, percent).
  Diese Antworten enthalten keine UUID; der Wert hängt nur an den Messdaten und am Abrufweg (ppo).
- Merkmale aus der Summary (Titel, Datum, REW-Version, Frequenzbereich) zur Zuordnung.
- ``sitzung_abruf_utc``: Abrufzeit der Summary; die UUID gilt nur für diese Sitzung.

Wer eine Messung in einer neuen Sitzung wieder aufnimmt, prüft ``daten_sha256`` und die Merkmale
erneut, nicht die UUID.
"""

from __future__ import annotations

import hashlib

from .models import DistortionCurve

UUID_ROLLE = "sitzungsgebundener Zugriffsschlüssel, keine dauerhafte Identität"


def data_fingerprint(curve: DistortionCurve) -> str:
    """Sitzungsunabhängiger Fingerabdruck der Messdaten (ohne UUID-haltige Antworten)."""
    src = curve.source
    joined = f"{src.raw_distortion_dbfs.raw_sha256}\n{src.raw_distortion_pct.raw_sha256}\n{src.ppo}"
    return hashlib.sha256(joined.encode("ascii")).hexdigest()


def durable_identity(curve: DistortionCurve, *, public: bool = False) -> dict:
    """Identitätsblock für Berichte (§3, Regel Datengrundlage P9).

    ``public=True`` für Vergleichs- und Kettenberichte: ohne Titel und ohne Abrufzeit
    (Festlegung 3a/3b/4: keine Titel oder Pfade, deterministische Ausgabe).
    """
    src = curve.source
    out = {
        "daten_sha256": data_fingerprint(curve),
        "date": src.date,
        "rew_version": src.rew_version,
        "start_freq": src.start_freq,
        "end_freq": src.end_freq,
        "uuid": curve.ref.uuid,
        "uuid_rolle": UUID_ROLLE,
    }
    if not public:
        out["title"] = curve.ref.title
        out["sitzung_abruf_utc"] = src.raw_summary.fetched_at_utc
    return out
