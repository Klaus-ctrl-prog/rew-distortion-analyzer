"""Provenienz einer REW-Antwort: ``RawResponse`` gemäß Spezifikation 1.3, §3 und §8.1.

``raw_sha256`` ist der SHA-256 über die unverändert empfangenen Bytes (vor JSON-Parsing).
Es wird nie über neu serialisiertes JSON gebildet.

FESTLEGUNG dieser Implementierung: ``fetched_at_utc`` muss ein ISO-8601-Zeitstempel mit Offset 0
sein (UTC). Naive Zeitstempel und andere Zeitzonen werden abgelehnt. Die Prüfung gilt im
Konstruktor,
also auch bei direktem Aufruf und bei ``dataclasses.replace`` (N8).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta

# Herkunft einer Antwort (Architektur Stufe 2a, FESTLEGUNG): HTTP-Antwort oder lokale Datei.
_SOURCE_KINDS = frozenset({"rew_api", "file"})


def _require_utc(ts: object) -> str:
    if not isinstance(ts, str):
        raise TypeError("fetched_at_utc muss ein String sein")
    try:
        dt = datetime.fromisoformat(ts)
    except ValueError:
        raise ValueError("fetched_at_utc ist kein ISO-8601-Zeitstempel") from None
    if dt.tzinfo is None or dt.utcoffset() != timedelta(0):
        raise ValueError("fetched_at_utc muss ein UTC-Zeitstempel mit Offset 0 sein")
    return ts


@dataclass(frozen=True)
class RawResponse:
    request_path: str
    # int bei source_kind="rew_api"; None bei source_kind="file" (Datei hat keinen HTTP-Status).
    http_status: int | None
    fetched_at_utc: str
    byte_length: int
    raw_sha256: str
    raw_bytes: bytes = field(repr=False, compare=False)
    # Platzhalter-Kennzeichnung (Projektleiter-Entscheidung Runde 3): Der Bericht markiert sie.
    placeholder: bool = field(default=False, compare=False)
    # "rew_api" (Standard, bisheriges Verhalten) oder "file" (Stufe 2a, lokale Antwortdatei).
    source_kind: str = field(default="rew_api", compare=False)

    def __post_init__(self) -> None:
        if not isinstance(self.request_path, str) or not self.request_path:
            raise ValueError("request_path fehlt")
        if not isinstance(self.source_kind, str) or self.source_kind not in _SOURCE_KINDS:
            raise ValueError("source_kind muss 'rew_api' oder 'file' sein")
        if self.source_kind == "file":
            if self.http_status is not None:
                raise ValueError(
                    "Datei-Antwort hat keinen HTTP-Status (http_status muss None sein)"
                )
        elif not isinstance(self.http_status, int) or isinstance(self.http_status, bool):
            raise TypeError("http_status muss eine ganze Zahl sein")
        _require_utc(self.fetched_at_utc)
        if not isinstance(self.raw_bytes, bytes):
            raise TypeError("raw_bytes muss bytes sein")
        if not self.verify():
            raise ValueError("Provenienz passt nicht zu den Bytes (Länge oder SHA-256)")

    @classmethod
    def from_bytes(
        cls,
        request_path: str,
        http_status: int | None,
        fetched_at_utc: str,
        raw_bytes: bytes,
        placeholder: bool = False,
        source_kind: str = "rew_api",
    ) -> "RawResponse":
        if not isinstance(raw_bytes, (bytes, bytearray)):
            raise TypeError("raw_bytes muss bytes sein")
        data = bytes(raw_bytes)
        return cls(
            request_path=request_path,
            http_status=http_status,
            fetched_at_utc=fetched_at_utc,
            byte_length=len(data),
            raw_sha256=hashlib.sha256(data).hexdigest(),
            raw_bytes=data,
            placeholder=placeholder,
            source_kind=source_kind,
        )

    def verify(self) -> bool:
        """True, wenn Länge und SHA-256 der gespeicherten Bytes zur Provenienz passen."""
        return (
            len(self.raw_bytes) == self.byte_length
            and hashlib.sha256(self.raw_bytes).hexdigest() == self.raw_sha256
        )
