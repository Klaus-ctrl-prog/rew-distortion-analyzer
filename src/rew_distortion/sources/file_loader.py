"""Lokaler Datei-Loader, Stufe 2a (Architektur ``architektur_stufe_2a.md``, FESTLEGUNG).

Ein Messungsverzeichnis enthält ``manifest.json`` und die fünf Antwortdateien, die dort benannt
sind.
Jede Datei wird genau einmal binär gelesen. Der SHA-256 wird über genau diese unveränderten Bytes
gebildet, bevor geparst wird (Spezifikation §3, §8.1).

Manifest-Format (FESTLEGUNG dieser Implementierung, keine Schema-Version)::

    {
      "uuid": "<uuid in Kleinbuchstaben>",
      "responses": {
        "version":          {"file": "<name>"},
        "measurement_list": {"file": "<name>"},
        "summary":          {"file": "<name>"},
        "distortion_dbfs":  {"file": "<name>"},
        "distortion_pct":   {"file": "<name>"}
      }
    }

Mehrere Rollen dürfen auf dieselbe Datei verweisen (FESTLEGUNG). Jede Rolle wird getrennt gelesen
und
gehasht; die Parser weisen unzulässige Kombinationen ab (z. B. falsche Header bei zwei
Distortion-Rollen).

Dateinamen sind reine Namen im Messungsverzeichnis (keine Unterordner). Die Endpunktpfade sind fest
(Spezifikation §2) und werden aus ``_ENDPOINTS`` und der UUID gebildet; das Manifest kann sie nicht
überschreiben. Der UUID-Abgleich erfolgt in ``assemble_measurement``.
"""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Mapping

from ..exceptions import (
    FileNotRegularError,
    FilePathRejectedError,
    FileTooLargeError,
    FileUnreadableError,
    InvalidDataLayoutError,
)
from ..models import DistortionCurve
from ..parsers import load_json
from ..parsers.measurements import _UUID
from ..provenance import RawResponse
from .assemble import PPO, ROLES, assemble_measurement

MANIFEST_NAME = "manifest.json"
# Größenlimits (FESTLEGUNG Stufe 2a; Herleitung ABGELEITET, nicht gemessen).
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_MANIFEST_BYTES = 1 * 1024 * 1024
MAX_TOTAL_BYTES = 25 * 1024 * 1024

# Feste Endpunktpfade (Spezifikation §2). ``{uuid}`` wird aus dem Manifest, ``{ppo}`` aus ``PPO``
# gebildet.
_ENDPOINTS = {
    "version": "/version",
    "measurement_list": "/measurements",
    "summary": "/measurements/{uuid}",
    "distortion_dbfs": "/measurements/{uuid}/distortion?unit=dBFS&ppo={ppo}",
    "distortion_pct": "/measurements/{uuid}/distortion?unit=percent&ppo={ppo}",
}

_FILE_ATTRIBUTE_REPARSE_POINT = 0x400  # Windows: Junctions, Symlinks, Reparse-Points
_SUPERSCRIPT_DIGITS = "¹²³"
_RESERVED_NAMES = frozenset(
    {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    | {f"COM{i}" for i in range(1, 10)} | {f"COM{c}" for c in _SUPERSCRIPT_DIGITS}
    | {f"LPT{i}" for i in range(1, 10)} | {f"LPT{c}" for c in _SUPERSCRIPT_DIGITS}
)
_FORBIDDEN_NAME_CHARS = frozenset('<>"|*?')
_MANIFEST_KEYS = frozenset({"uuid", "responses"})
_ENTRY_KEYS = frozenset({"file"})


@dataclass(frozen=True)
class FileMeasurement:
    """Eine Messung aus Dateien: beanspruchte UUID und fünf ``RawResponse`` nach Rolle."""

    uuid: str
    responses: Mapping[str, RawResponse]


def _now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _is_link_or_reparse(st: os.stat_result) -> bool:
    return stat.S_ISLNK(st.st_mode) or bool(
        getattr(st, "st_file_attributes", 0) & _FILE_ATTRIBUTE_REPARSE_POINT
    )


def _endpoint_paths(uuid: str) -> dict[str, str]:
    return {role: template.format(uuid=uuid, ppo=PPO) for role, template in _ENDPOINTS.items()}


def _check_directory(root: str) -> None:
    try:
        st = os.lstat(root)
    except (OSError, ValueError):  # ValueError z. B. bei eingebettetem NUL im Verzeichnisnamen
        raise FileUnreadableError() from None
    if _is_link_or_reparse(st) or not stat.S_ISDIR(st.st_mode):
        raise FileNotRegularError()


def _check_name_syntax(name: str) -> None:
    """Syntaktische Regeln für Dateinamen aus dem Manifest. Verstöße ergeben
    ``FILE_PATH_REJECTED``.
    """
    if not name or name in (".", "..") or any(ch in name for ch in ("/", "\\", ":", "\x00")):
        raise FilePathRejectedError()
    # Windows-unzulässige Zeichen, Steuerzeichen, Surrogate; Endung auf Leerzeichen oder Punkt.
    if any(
        ch in _FORBIDDEN_NAME_CHARS or ord(ch) < 32 or ord(ch) == 127 or 0xD800 <= ord(ch) <= 0xDFFF
        for ch in name
    ):
        raise FilePathRejectedError()
    if name.endswith((" ", ".")):
        raise FilePathRejectedError()
    stem = name.split(".", 1)[0].rstrip(" .").upper()
    if stem in _RESERVED_NAMES:
        raise FilePathRejectedError()


def _check_containment(root: str, name: str) -> None:
    """Auflösung nach der Link-Prüfung: der reale Pfad muss innerhalb des Verzeichnisses liegen."""
    try:
        real_root = os.path.normcase(os.path.realpath(root))
        real_file = os.path.normcase(os.path.realpath(os.path.join(root, name)))
        inside = os.path.commonpath([real_root, real_file]) == real_root
    except (OSError, ValueError):
        raise FilePathRejectedError() from None
    if not inside or real_file == real_root:
        raise FilePathRejectedError()


def _read_named(root: str, name: str, limit: int) -> bytes:
    """Liest eine benannte Datei genau einmal binär, mit Typ-, Größen- und Ersetzungsprüfung.

    Reihenfolge: Namenssyntax, dann Link-/Reparse-Prüfung per ``lstat`` (vor jeder Pfadauflösung),
    dann Verzeichnisgrenze, dann Größe und Lesen mit ``fstat``-Nachprüfung.
    """
    _check_name_syntax(name)
    path = os.path.join(root, name)
    try:
        before = os.lstat(path)
        if _is_link_or_reparse(before) or not stat.S_ISREG(before.st_mode):
            raise FileNotRegularError()
    except (OSError, ValueError):
        raise FileUnreadableError() from None
    _check_containment(root, name)
    try:
        if before.st_size > limit:
            raise FileTooLargeError()
        with open(path, "rb") as fh:
            after = os.fstat(fh.fileno())
            # Zwischen lstat und open ersetzte Datei abweisen (TOCTOU).
            if not stat.S_ISREG(after.st_mode) or (after.st_dev, after.st_ino) != (
                before.st_dev,
                before.st_ino,
            ):
                raise FileNotRegularError()
            data = fh.read(limit + 1)
    except (OSError, ValueError):
        raise FileUnreadableError() from None
    if len(data) > limit:
        raise FileTooLargeError()
    return data


def _parse_manifest(raw: bytes) -> tuple[str, dict[str, str]]:
    doc = load_json(raw)
    if not isinstance(doc, dict) or set(doc) != _MANIFEST_KEYS:
        raise InvalidDataLayoutError()
    uuid = doc["uuid"]
    if not isinstance(uuid, str) or not _UUID.fullmatch(uuid):
        raise InvalidDataLayoutError()
    responses = doc["responses"]
    if not isinstance(responses, dict) or set(responses) != set(ROLES):
        raise InvalidDataLayoutError()
    names: dict[str, str] = {}
    for role in ROLES:
        entry = responses[role]
        if not isinstance(entry, dict) or set(entry) != _ENTRY_KEYS:
            raise InvalidDataLayoutError()
        name = entry["file"]
        if not isinstance(name, str) or not name:
            raise InvalidDataLayoutError()
        names[role] = name
    return uuid, names


def load_file_measurement(
    directory,
    *,
    max_file_bytes: int = MAX_FILE_BYTES,
    max_manifest_bytes: int = MAX_MANIFEST_BYTES,
    max_total_bytes: int = MAX_TOTAL_BYTES,
) -> FileMeasurement:
    """Liest ein Messungsverzeichnis und erzeugt fünf ``RawResponse`` mit ``source_kind="file"``.

    Die Größenparameter dienen den Tests; die Standardwerte sind die Festlegung der Stufe 2a.
    """
    root = os.fspath(directory)
    _check_directory(root)
    manifest_bytes = _read_named(root, MANIFEST_NAME, max_manifest_bytes)
    total = len(manifest_bytes)
    uuid, names = _parse_manifest(manifest_bytes)
    # Alle Dateinamen syntaktisch prüfen, bevor die erste Antwortdatei gelesen wird.
    for role in ROLES:
        _check_name_syntax(names[role])
    paths = _endpoint_paths(uuid)
    responses: dict[str, RawResponse] = {}
    for role in ROLES:
        data = _read_named(root, names[role], max_file_bytes)
        total += len(data)
        if total > max_total_bytes:
            raise FileTooLargeError()
        responses[role] = RawResponse.from_bytes(
            paths[role], None, _now_utc(), data, source_kind="file",
        )
    return FileMeasurement(uuid=uuid, responses=responses)


def load_file_curve(directory, **limits) -> DistortionCurve:
    """Komfortfunktion: Verzeichnis → ``DistortionCurve`` über die gemeinsame Assembly."""
    measurement = load_file_measurement(directory, **limits)
    return assemble_measurement(measurement.responses, uuid=measurement.uuid)
