"""Einmalige GET-only-Erfassung der REW-Rohantworten (Spezifikation 1.3, §3/§8.1).

STATUS: Entwurf (Implementierung). Die AUSFUEHRUNG ist NICHT freigegeben und erfordert
eine gesonderte ausdrueckliche Freigabe des Projektleiters.

Umfang: 29 GET-Responses fuer die 9 bestaetigten Messungen
  - 19 Git-Kandidaten:  /version, 9 x Distortion dBFS, 9 x Distortion percent (ppo=3)
  - 10 nur lokal:       /measurements, 9 x /measurements/{uuid}
Alle Dateien werden ausschliesslich ausserhalb des Repositorys unter LOCAL_ROOT abgelegt
(Standard: <Repo-Ordner>-local/fixtures, ueberschreibbar mit --local-root).
Die Uebernahme der 19 Git-Kandidaten ins Repository (inkl. Datenschutz-Scan) ist ein
separater, spaeter freizugebender Schritt und NICHT Teil dieses Skripts.

Ordnerlayout je Erfassung (capture_<UTC-Zeitstempel>/):
  originals/                  alle Rohbytes, die die Transportpruefung bestanden haben
  originals/error_responses/  Rohbytes mit fehlgeschlagener Transportpruefung (inkl. *.partial.body)
  git_candidates/             NUR byte-identische Kopien der 19 Git-Kandidaten (Phase 2)
  journal.jsonl               append-only Ereignisprotokoll
  manifest.json               Manifest (Fallback: manifest.fallback.json)

Ablauf je Request: senden -> Rohbytes empfangen und hashen -> exklusiv speichern, zuruecklesen
und Hash pruefen -> Metadaten schreiben -> Transportpruefung -> JSON-Parsing (aus der
gespeicherten Datei) und fachliche Pruefung. Erst wenn alle 29 Requests erfolgreich waren und
die Plausibilitaet stimmt, folgt Phase 2 (byte-identische Kopien der Git-Kandidaten).
Jeder Statuswechsel laeuft ueber set_status() und wird im Journal protokolliert.
Nichts wird geloescht, umbenannt oder ueberschrieben.

Statusmodell je Eintrag (genau sechs Statusfelder): request_status, write_status, meta_status,
transport_status, validation_status, git_copy_status. finalize_statuses() loest offene Werte
deterministisch auf; COMPLETE vergibt ausschliesslich overall_status().

Bekannte Einschraenkungen:
  - Die Erkennung absoluter Pfade ist eine Heuristik; exotische Formen (z. B.
    Umgebungsvariablen wie %USERPROFILE%) werden nicht erkannt.
  - Fehler beim Wiederoeffnen des Journals oder beim Protokollieren der Manifest-Ereignisse
    verhindern den Abschlussmarker (kein COMPLETE). Nur auf der Konsole sichtbar bleiben Fehler
    beim Protokollieren von completion_marker_written und beim abschliessenden Schliessen des
    Journals.
  - Bei TIMEOUT_DURING_READ und READ_ERROR liefert urllib keine Teilbytes.
  - Scheitert die Speicherung eines Body, gilt die Transportpruefung als FAILED (Abweichung
    von einer reinen Antwortpruefung; so bleibt validation_status konsistent).

Konsumregel: Eine Erfassung ist nur dann vollstaendig, wenn capture_complete.json vorhanden und
gueltig ist und sein manifest_sha256 mit manifest.json uebereinstimmt; der Status im Manifest
selbst ist nie COMPLETE (PENDING_CONFIRMATION).
"""
from __future__ import annotations

import argparse
from typing import BinaryIO
import hashlib
import http.client
import json
import math
import os
import re
import socket
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = "http://127.0.0.1:4735"
PPO = 3
TIMEOUT_S = 60  # Arbeitswert (OFFEN)
REPO = Path(__file__).resolve().parents[1]
DEFAULT_LOCAL_ROOT = REPO.parent / (REPO.name + "-local") / "fixtures"
LOCAL_ROOT = DEFAULT_LOCAL_ROOT  # wird in main() durch --local-root ersetzt

# (Nr, UUID, Titel, rewVersion, containingFileName) - vom Projektleiter bestaetigt
MEASUREMENTS = [
    (
        1,
        "d098ae5a-5c00-4c2e-bfa7-3bb998559f00",
        "L+R Feb 2",
        "V5.40 beta 115",
        "6eq 135° bei trennfrequenz 90hz.mdat",
    ),
    (2, "801903df-f73f-43d5-978b-424656061804", "mt re", "V5.20.13", "18 Sinus Messungen.mdat"),
    (3, "22a6c441-c2d5-450b-b03e-db60274735d1", "mt li", "V5.20.13", "18 Sinus Messungen.mdat"),
    (4, "71d1e532-c55e-4507-9714-23e9d607e2b9", "bass", "V5.20.13", "18 Sinus Messungen.mdat"),
    (5, "d8534f3b-927d-4347-b17f-365b0e7bb280", "5", "V5.20.13", "18 Sinus Messungen.mdat"),
    (6, "f82b413e-21f1-461b-9836-af5e8936861c", "6", "V5.20.13", "18 Sinus Messungen.mdat"),
    (7, "c6c0bd3e-0e4c-436f-a40b-6cbb12397a8d", "ht li", "V5.20.13", "18 Sinus Messungen.mdat"),
    (8, "6e4fd194-a292-4552-8855-5819de96a43a", "ht re", "V5.20.13", "18 Sinus Messungen.mdat"),
    (
        9,
        "b2753155-3e57-4de5-8bba-2f312f7c631a",
        "04.02.23 10:01",
        "V5.20.13",
        "18 Sinus Messungen.mdat",
    ),
]
TYPE = "THD vs frequency with stimulus sine sweep"
HARM = [f"H{n}" for n in range(2, 10)]
HEADERS = {
    "dBFS": ["Freq (Hz)", "Fundamental (dBFS)", "THD (dBFS)", "Noise (dBFS)"]
    + [f"{h} (dBFS)" for h in HARM],
    "percent": ["Freq (Hz)", "Fundamental (dB)", "THD (%)", "Noise (%)"]
    + [f"{h} (%)" for h in HARM],
}
EXPECTED_COUNTS = {
    "rows": 270,
    "rows_with_harmonics": 251,
    "hn_values": 1715,
    "noise_values": 270,
}  # bestaetigt durch capture_20261127T112555906373Z (19 NO_HARMONICS-Zeilen)
# Belegt in doc.json (MeasurementSummary) und in den Abrufen vom 27.11.2026.
# containingFileName = nur Dateiname (Identitaet); containingFilePath = voller lokaler Pfad
# (wird nie verwendet und nie ausgegeben).
SUMMARY_KEYS_REQUIRED = {"uuid", "title", "rewVersion", "containingFileName"}
# doc.json APIResponse: properties message (string), validValues (array of string).
# message ist Pflicht (Projektvorgabe; bei /version stets beobachtet).
APIRESPONSE_KEYS = {"message", "validValues"}
DISTORTION_KEYS = {"measurement", "type", "columnHeaders", "data"}  # doc.json Distortion + Abrufe

GIT_CANDIDATE_KINDS = {"version", "distortion_dBFS", "distortion_percent"}
LOCAL_ONLY_KINDS = {"measurement_list", "summary"}


def _distortion_path(uuid: str, unit: str) -> str:
    return f"/measurements/{uuid}/distortion?unit={unit}&ppo={PPO}"


# Exakt die 29 geplanten Request-Pfade, aus MEASUREMENTS abgeleitet (kein generischer UUID-Regex).
ALLOWED_REQUEST_PATHS = (
    {"/version", "/measurements"}
    | {f"/measurements/{m[1]}" for m in MEASUREMENTS}
    | {_distortion_path(m[1], u) for m in MEASUREMENTS for u in ("dBFS", "percent")}
)
# Exakt die 19 Git-Kandidaten-Pfade.
GIT_CANDIDATE_PATHS = {"/version"} | {
    _distortion_path(m[1], u) for m in MEASUREMENTS for u in ("dBFS", "percent")
}

STATUS_FIELDS = (
    "request_status",
    "write_status",
    "meta_status",
    "transport_status",
    "validation_status",
    "git_copy_status",
)
STATUS_VALUES = {
    "request_status": {
        "SENT",
        "RESPONSE_RECEIVED",
        "HTTP_ERROR_RESPONSE",
        "TRANSPORT_ERROR",
        "TIMEOUT",
        "TIMEOUT_DURING_READ",
        "READ_ERROR",
        "INCOMPLETE_READ",
        "PROTOCOL_ERROR",
        "URL_MISMATCH",
        "FETCH_EXCEPTION",
        "ABORTED_UNEXPECTED",
    },
    "write_status": {
        "WRITTEN_VERIFIED",
        "REFUSED_EXISTS",
        "WRITE_FAILED_POSSIBLY_PARTIAL",
        "READBACK_FAILED",
        "READBACK_MISMATCH",
        "STORE_EXCEPTION",
        "NOT_APPLICABLE",
        "ABORTED_UNEXPECTED",
    },
    "meta_status": {
        "WRITTEN",
        "META_REFUSED_EXISTS",
        "META_REFUSED_ABS_PATH",
        "META_FAILED_POSSIBLY_PARTIAL",
        "NOT_APPLICABLE",
        "ABORTED_UNEXPECTED",
    },
    "transport_status": {"OK", "FAILED", "NOT_APPLICABLE", "ABORTED_UNEXPECTED"},
    "validation_status": {
        "OK",
        "TRANSPORT_FAILED",
        "JSON_ERROR",
        "FAILED",
        "SKIPPED_AFTER_ABORT",
        "ABORTED_UNEXPECTED",
    },
    "git_copy_status": {
        "NOT_APPLICABLE",
        "COPIED_VERIFIED",
        "NOT_COPIED_INVALID",
        "COPY_FAILED",
        "SKIPPED_AFTER_ABORT",
    },
}
REQUEST_TERMINAL = STATUS_VALUES["request_status"] - {"SENT"}
META_FIELDS = ("request_path", "http_status", "fetched_at_utc", "byte_length", "raw_sha256")

# ---------------------------------------------------------------------------
# Erkennung und Bereinigung absoluter Pfade - EINE gemeinsame Definition fuer beides.
# Heuristik. Abgedeckt: Windows-Laufwerk (C:\, C:/), erweiterte Praefixe (\\?\, \\.\), UNC
# (\\server\share, //server/share; nicht "scheme://"), file:-URI, ~/ bzw. ~\, root-relative
# Windows-Pfade (\Name\...) und beliebige absolute POSIX-Pfade (/irgendwas...), auch nach ":",
# "-" oder "=". REW-API-Pfade sind nur exakt die geplanten Pfade ausgenommen.
# Nicht erkannt: Umgebungsvariablen wie %USERPROFILE%.
# ---------------------------------------------------------------------------
_PATH_START = re.compile(
    r"(?i)"
    r"\\{2,}[?.]\\+"                                   # \\?\  \\.\  (auch repr-maskiert)
    r"|(?<![A-Za-z0-9])[a-z]:[\\/]"                    # C:\  C:/
    r"|(?<![\\/])\\{2,}[^\\/\s'\"]+\\+[^\\/\s'\"]+"   # \\server\share (auch repr-maskiert)
    r"|(?<![\w\\])\\[^\\/\s'\"]+\\"                   # \Name\ (root-relativ, einfache Backslashes)
    r"|(?<![:/])//[^/\s'\"]+/[^/\s'\"]+"               # //server/share (nicht nach "scheme:")
    r"|\bfile:/"                                       # file:/  file:///
    r"|(?<![\w.~/\\])~[\\/]"                           # ~/  ~\
    r"|(?<![\w./\\])/[^\s/'\"]+"                       # beliebiger absoluter POSIX-Pfad
)
_TOKEN_END = re.compile(r"[\s'\")\],:]")


def _is_api_token(text: str, s: int) -> bool:
    """True, wenn das Token ab dem Schraegstrich exakt ein geplanter REW-API-Pfad ist."""
    m = _TOKEN_END.search(text, s)
    tok = text[s:m.start()] if m else text[s:]
    return tok in ALLOWED_REQUEST_PATHS


def _line_end(text: str, s: int) -> int:
    e = s
    while e < len(text) and text[e] not in "\r\n":
        e += 1
    return e


_QUOTE_DELIMS = set(",)]};:")


def _is_closing(text: str, q: int, quote: str) -> bool:
    """Gleiches Anfuehrungszeichen bei q, gefolgt von Textende, Whitespace oder einem Trenner."""
    if text[q] != quote:
        return False
    nxt = text[q + 1] if q + 1 < len(text) else ""
    return nxt == "" or nxt.isspace() or nxt in _QUOTE_DELIMS


def _quoted_end(text: str, s: int, quote: str) -> int:
    """Ende einer in Anfuehrungszeichen stehenden Spanne. Kandidat ist ein gleiches
    Anfuehrungszeichen,
    dem Textende, Whitespace oder ein Trenner (, ) ] } : ;) folgt. Ein Kandidat q wird nur
    akzeptiert,
    wenn das Segment von q+1 bis zum naechsten Kandidaten (oder bis Zeilenende)
    weder \\ noch / enthaelt;
    sonst wird der naechste Kandidat geprueft. Zusatz: Verworfen wird ein Kandidat auch, wenn das
    Segment bis zum naechsten Kandidaten nicht leer ist und dieser am Textende oder vor einem
    Zeilenende steht. Ohne akzeptierten Kandidaten: Zeilenende."""
    q = text.find(quote, s)
    while q >= 0:
        if _is_closing(text, q, quote):
            nq = text.find(quote, q + 1)
            while nq >= 0 and not _is_closing(text, nq, quote):
                nq = text.find(quote, nq + 1)
            seg_end = nq if nq >= 0 else _line_end(text, q + 1)
            segment = text[q + 1:seg_end]
            end_rule = nq >= 0 and segment != "" and (nq + 1 >= len(text) or text[nq + 1] in "\r\n")
            if "\\" not in segment and "/" not in segment and not end_rule:
                return q
        q = text.find(quote, q + 1)
    return _line_end(text, s)


def _path_spans(text: str) -> list[tuple[int, int]]:
    """Spannen absoluter Pfade. Steht vor dem Pfad ein Anfuehrungszeichen, endet die Spanne beim
    passenden schliessenden Anfuehrungszeichen (siehe _quoted_end), sonst am Zeilenende bzw.
    Textende."""
    spans: list[tuple[int, int]] = []
    for m in _PATH_START.finditer(text):
        s = m.start()
        if text[s] == "/" and not text.startswith("//", s) and _is_api_token(text, s):
            continue  # geplanter REW-API-Pfad, kein Dateisystempfad
        before = text[s - 1] if s > 0 else ""
        if before in ("'", '"'):
            e = _quoted_end(text, s, before)
        else:
            e = _line_end(text, s)
        if spans and s <= spans[-1][1]:
            spans[-1] = (spans[-1][0], max(spans[-1][1], e))
        else:
            spans.append((s, e))
    return spans


class CaptureAbort(RuntimeError):
    """Erwarteter Abbruch der Erfassung (Pruefung, Speicherung, Plausibilitaet)."""


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Keine Weiterleitungen: jede 3xx-Antwort wird zur HTTPError.

    Stdlib-Fakten (Python 3.12): HTTPErrorProcessor leitet alle Nicht-2xx an OpenerDirector.error()
    weiter; dort ruft http_error_30x redirect_request() auf. Liefert dies None, folgt kein weiterer
    Request, und HTTPDefaultErrorHandler wirft HTTPError mit lesbarem Body. build_opener ersetzt
    den Standard-HTTPRedirectHandler durch diese Unterklasse.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = urllib.request.build_opener(
    urllib.request.ProxyHandler({}), NoRedirectHandler()
)  # keine Proxys


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def sanitize(text: str) -> str:
    """Ersetzt LOCAL_ROOT/REPO (auch doppelt-escaped) und alle erkannten Pfadspannen durch
    <PATH>.
    """
    for p in (str(LOCAL_ROOT), str(REPO)):
        text = text.replace(p.replace("\\", "\\\\"), "<PATH>").replace(p, "<PATH>")
    for s, e in reversed(_path_spans(text)):
        text = text[:s] + "<PATH>" + text[e:]
    if _path_spans(text):
        return "<REDACTED>"
    return text


def find_abs_paths(obj, ctx: str = "") -> list:
    """Fundstellen absoluter Pfade; request_path-Werte werden per exakter Allowlist geprueft."""
    hits: list = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "request_path":
                if not (isinstance(v, str) and v in ALLOWED_REQUEST_PATHS):
                    hits.append(f"{ctx}.request_path")
                continue
            hits += find_abs_paths(k, f"{ctx}.<key>") + find_abs_paths(v, f"{ctx}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            hits += find_abs_paths(v, f"{ctx}[{i}]")
    elif isinstance(obj, str) and _path_spans(obj):
        hits.append(ctx or "<str>")
    return hits


def _err(exc: BaseException, step: str) -> dict:
    """Strukturierte Fehlerinfo: nur Klassennamen, int-Fehlercodes und ein fester
    Schritt-Bezeichner.
    Keine Meldungstexte, keine Argumente, keine Dateinamen."""
    def _code(v):
        return v if isinstance(v, int) and not isinstance(v, bool) else None
    cause = None
    if isinstance(exc, urllib.error.URLError) and isinstance(exc.reason, BaseException):
        cause = exc.reason
    elif isinstance(exc.__cause__, BaseException):
        cause = exc.__cause__
    return {
        "step": step,
        "exception": type(exc).__name__,
        "errno": _code(getattr(exc, "errno", None)),
        "cause": type(cause).__name__ if cause is not None else None,
        "cause_errno": _code(getattr(cause, "errno", None)),
    }


class Journal:
    """Append-only-Ereignisprotokoll. Fehler beim Schreiben/Schliessen werden gesammelt.

    Ablauf am Ende: schliessen -> Fehler ins Manifest -> im Anhaengemodus ("ab", bestehender
    Inhalt bleibt unveraendert) erneut oeffnen fuer die Manifest-Ereignisse -> endgueltig
    schliessen.
    """

    def __init__(self, path: Path):
        self.path = path
        self.errors: list = []  # Eintraege: strukturierte _err-Dicts oder feste Texte
        self._f: BinaryIO | None = open(path, "xb")  # Fehler hier -> Abbruch VOR jedem Request

    def log(self, **event) -> None:
        event = {"t": now(), **event}
        hits = find_abs_paths(event, "journal")
        if hits:  # niemals Pfade ins Journal; Ereignis entschaerft protokollieren
            event = {
                "t": event["t"],
                "event": "journal_event_redacted",
                "orig_event": str(event.get("event")),
                "abs_path_fields": hits,
            }
        if self._f is None:
            self.errors.append(
                {
                    "step": "journal_write",
                    "exception": None,
                    "errno": None,
                    "cause": None,
                    "cause_errno": None,
                    "skipped_event": str(event.get("event")),
                }
            )
            return
        try:
            self._f.write(
                (json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
            )
            self._f.flush()
            os.fsync(self._f.fileno())
        except (OSError, ValueError) as e:
            self.errors.append(_err(e, "journal_write"))

    def close(self) -> None:
        if self._f is None:
            return
        try:
            self._f.close()
        except OSError as e:
            self.errors.append(_err(e, "journal_close"))
        finally:
            self._f = None

    def reopen_append(self) -> None:
        try:
            self._f = open(self.path, "ab")  # Anhaengen; vorhandener Inhalt bleibt unveraendert
        except OSError as e:
            self._f = None
            self.errors.append(_err(e, "journal_reopen"))


_ACTIVE_JOURNAL: Journal | None = None  # Ziel fuer die Journalisierung von Statuswechseln


def _jlog(journal: Journal | None, **event) -> None:
    if journal is not None:
        journal.log(**event)


def _git_env() -> dict:
    """Umgebung ohne GIT_*-Variablen, die die Repository-Erkennung veraendern koennen."""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def inside_git_worktree(target: Path) -> bool | None:
    """True/False, wenn die Pruefung eindeutig ist (nearest existierender Vorfahr); sonst None."""
    probe = target
    while not probe.exists():
        if probe.parent == probe:
            return None
        probe = probe.parent
    try:
        r = subprocess.run(["git", "-C", str(probe), "rev-parse", "--is-inside-work-tree"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           stdin=subprocess.DEVNULL, timeout=30, env=_git_env())
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode == 0 and r.stdout.strip() == "true":
        return True
    if r.returncode == 128 and "not a git repository" in r.stderr.lower():
        return False
    return None


def set_status(entry: dict, field: str, value: str) -> None:
    """EINZIGE Stelle fuer Statuswechsel. Erlaubt: PENDING -> Wert; NOT_EXECUTED -> SENT;
    SENT -> Endwert. Alles andere wird NICHT angewendet, als Konflikt vermerkt und abgebrochen."""
    if field not in STATUS_FIELDS:
        raise CaptureAbort(f"unbekanntes Statusfeld: {field}")
    cur = entry[field]
    if field == "request_status":
        allowed = (cur == "NOT_EXECUTED" and value == "SENT") or (
            cur == "SENT" and value in REQUEST_TERMINAL
        )
    else:
        allowed = cur == "PENDING" and value in STATUS_VALUES[field]
    if not allowed:
        entry["status_conflicts"].append(f"{field}: {cur} -> {value}")
        raise CaptureAbort(f"Statuskonflikt seq {entry['seq']}: {field} {cur} -> {value}")
    entry[field] = value
    if _ACTIVE_JOURNAL is not None:
        _ACTIVE_JOURNAL.log(event="status", seq=entry["seq"], field=field, value=value)


def _fail(entry: dict, status: str, exc: BaseException) -> None:
    step = "fetch_read" if status in ("TIMEOUT_DURING_READ", "READ_ERROR") else "fetch_open"
    entry["error"] = _err(exc, step)
    entry["fetched_at_utc"] = now()
    set_status(entry, "request_status", status)
    return None


def _san_value(v):
    """Sanitizing fuer Header- und URL-Werte; Nicht-Strings (z. B. None) bleiben unveraendert."""
    return sanitize(v) if isinstance(v, str) else v


def fetch(entry: dict) -> bytes | None:
    """GET senden und Rohbytes lesen. Setzt request_status genau einmal (terminal). Parst nie.

    Liefert die unveraenderten Bytes (auch bei HTTP-Fehler, Teilantwort, URL-Abweichung) oder None,
    wenn keine Antwort gelesen werden konnte. Unerwartete Ausnahmen werden NICHT abgefangen.
    """
    path = entry["request_path"]
    req = urllib.request.Request(
        BASE + path,
        method="GET",
        headers={"Accept-Encoding": "identity", "Accept": "application/json"},
    )
    try:
        resp = OPENER.open(req, timeout=TIMEOUT_S)
    except urllib.error.HTTPError as e:  # 3xx/4xx/5xx: Body ist lesbar (fp nie None)
        resp = e
    except http.client.HTTPException as e:  # vor OSError, da RemoteDisconnected auch OSError ist
        _fail(entry, "PROTOCOL_ERROR", e)
        return None
    except urllib.error.URLError as e:
        if isinstance(e.reason, (socket.timeout, TimeoutError)):
            _fail(entry, "TIMEOUT", e)
            return None
        _fail(entry, "TRANSPORT_ERROR", e)
        return None
    except (socket.timeout, TimeoutError) as e:
        _fail(entry, "TIMEOUT", e)
        return None
    except OSError as e:
        _fail(entry, "TRANSPORT_ERROR", e)
        return None

    is_http_error = isinstance(resp, urllib.error.HTTPError)
    h = resp.headers
    entry.update(
        http_status=resp.code if is_http_error else resp.status,
        content_type=_san_value(h.get("Content-Type")),
        content_encoding_values=[_san_value(v) for v in h.get_all("Content-Encoding") or []],
        content_length_values=[_san_value(v) for v in h.get_all("Content-Length") or []],
        final_url=_san_value(resp.geturl()),
    )
    partial = False
    try:
        with resp:
            body = resp.read()  # nach Transport-Decoding (chunked), vor JSON-Parsing
    except (
        http.client.IncompleteRead
    ) as e:  # Verbindungsabbruch waehrend des Lesens; Teilbytes behalten
        partial = True
        body = bytes(e.partial or b"")
        entry["error"] = _err(e, "fetch_read")
    except (socket.timeout, TimeoutError) as e:
        _fail(entry, "TIMEOUT_DURING_READ", e)
        return None
    except (http.client.HTTPException, OSError) as e:
        _fail(entry, "READ_ERROR", e)
        return None

    if partial:
        status = "INCOMPLETE_READ"
    elif is_http_error:
        status = "HTTP_ERROR_RESPONSE"
    else:
        status = "RESPONSE_RECEIVED"
    if status != "INCOMPLETE_READ" and entry["final_url"] != BASE + path:
        status = "URL_MISMATCH"
    entry["partial_body"] = partial
    entry["fetched_at_utc"] = now()  # erst nach Abschluss des Lesens
    entry["byte_length"] = len(body)
    entry["raw_sha256"] = hashlib.sha256(body).hexdigest()
    set_status(entry, "request_status", status)
    return body


def transport_check(e: dict, body: bytes) -> tuple[bool, str]:
    """Reine Transportpruefung ohne Parsing. Bestimmt nur den Ablageordner und den
    Transportstatus.
    """
    p = e["request_path"]
    if e["request_status"] != "RESPONSE_RECEIVED":
        return False, f"{p}: Request-Status {e['request_status']}"
    if e["http_status"] != 200:
        return False, f"{p}: HTTP {e['http_status']}"
    if e["final_url"] != BASE + p:
        return False, f"{p}: URL-Abweichung"
    enc = {v.strip().lower() for v in e["content_encoding_values"]}
    if len(enc) > 1 or not enc.issubset({"", "identity"}):
        return False, f"{p}: Content-Encoding {sorted(enc)!r} - Byte-Ebene nicht eindeutig"
    if len(body) == 0:
        return False, f"{p}: leere Antwort"
    cl = {v.strip() for v in e["content_length_values"]}
    if len(cl) > 1:
        return False, f"{p}: mehrere Content-Length-Werte"
    if cl:
        v = next(iter(cl))
        if not re.fullmatch(r"[0-9]+", v) or int(v) != len(body):
            return False, f"{p}: Content-Length {v!r} != {len(body)}"
    return True, ""


def _size_or_none(p: Path):
    try:
        return p.stat().st_size if p.exists() else 0
    except OSError:
        return None


def store(entry: dict, body: bytes, root: Path, folder: Path) -> None:
    """Rohbytes exklusiv sichern, zuruecklesen, Hash pruefen, dann Metadaten. Kein Parsing."""
    stem = entry["stem"] + (".partial" if entry.get("partial_body") else "")
    bpath = folder / f"{stem}.body"
    mpath = folder / f"{stem}.meta.json"
    entry["stored_in"] = folder.relative_to(root).as_posix()
    entry["body_file"] = bpath.relative_to(root).as_posix()
    entry["meta_file"] = mpath.relative_to(root).as_posix()
    try:
        with open(bpath, "xb") as f:  # exklusiv: niemals ueberschreiben
            f.write(body)
            f.flush()
            os.fsync(f.fileno())
    except FileExistsError:
        set_status(entry, "write_status", "REFUSED_EXISTS")
        set_status(entry, "meta_status", "NOT_APPLICABLE")
        return
    except OSError as e:
        entry["write_error"] = _err(e, "store_body_write")
        entry["bytes_on_disk"] = _size_or_none(bpath)
        set_status(entry, "write_status", "WRITE_FAILED_POSSIBLY_PARTIAL")
        set_status(entry, "meta_status", "NOT_APPLICABLE")
        return
    try:
        back = bpath.read_bytes()
    except OSError as e:
        entry["write_error"] = _err(e, "store_body_readback")
        set_status(entry, "write_status", "READBACK_FAILED")
        set_status(entry, "meta_status", "NOT_APPLICABLE")
        return
    if len(back) != entry["byte_length"] or hashlib.sha256(back).hexdigest() != entry["raw_sha256"]:
        set_status(entry, "write_status", "READBACK_MISMATCH")
        set_status(entry, "meta_status", "NOT_APPLICABLE")
        return
    set_status(entry, "write_status", "WRITTEN_VERIFIED")

    meta = {k: entry.get(k) for k in META_FIELDS}
    hits = find_abs_paths(meta, "meta")
    if hits:
        entry["meta_error"] = ", ".join(hits)
        set_status(entry, "meta_status", "META_REFUSED_ABS_PATH")
        return
    try:
        with open(mpath, "xb") as f:
            f.write(
                (json.dumps(meta, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode(
                    "utf-8"
                )
            )
            f.flush()
            os.fsync(f.fileno())
    except FileExistsError:
        set_status(entry, "meta_status", "META_REFUSED_EXISTS")
    except OSError as e:
        entry["meta_error"] = _err(e, "store_meta_write")
        set_status(entry, "meta_status", "META_FAILED_POSSIBLY_PARTIAL")
    else:
        set_status(entry, "meta_status", "WRITTEN")


def _pairs_no_dup(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("doppelte JSON-Schluessel")
    return dict(pairs)


def _finite_number(x) -> bool:
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    try:
        return math.isfinite(x)
    except OverflowError:
        return False


def check_version(doc) -> None:
    """Exakt nach doc.json APIResponse: message (string, Pflicht), validValues (array of string,
    optional).
    """
    if not isinstance(doc, dict):
        raise CaptureAbort("/version: kein JSON-Objekt")
    extra = set(doc) - APIRESPONSE_KEYS
    if extra:
        raise CaptureAbort(f"/version: nicht dokumentierte Felder {sorted(extra)}")
    if not isinstance(doc.get("message"), str):
        raise CaptureAbort("/version: message fehlt oder ist kein String")
    if "validValues" in doc:
        vv = doc["validValues"]
        if not (isinstance(vv, list) and all(isinstance(x, str) for x in vv)):
            raise CaptureAbort("/version: validValues ist kein Array von Strings")


def _measurement(uuid: str) -> tuple:
    return next(m for m in MEASUREMENTS if m[1] == uuid)


def check_measurement_list(doc) -> None:
    if not isinstance(doc, dict):
        raise CaptureAbort("/measurements: kein JSON-Objekt")
    if not all(isinstance(k, str) and re.fullmatch(r"[0-9]+", k) for k in doc):
        raise CaptureAbort("/measurements: Schluessel sind keine Index-Strings")
    if len(doc) != len(MEASUREMENTS):
        raise CaptureAbort(f"/measurements: {len(doc)} statt {len(MEASUREMENTS)} Messungen")
    rows = []
    for k, m in doc.items():
        if not isinstance(m, dict) or not SUMMARY_KEYS_REQUIRED <= set(m):
            raise CaptureAbort(f"/measurements[{k}]: Pflichtfelder fehlen")
        vals = (m["uuid"], m["title"], m["rewVersion"], m["containingFileName"])
        if not all(isinstance(x, str) for x in vals):  # Typpruefung VOR dem Sortieren
            raise CaptureAbort(f"/measurements[{k}]: Feld ist kein String")
        rows.append(vals)
    uuids = [r[0] for r in rows]
    if len(set(uuids)) != len(uuids):
        raise CaptureAbort("/measurements: doppelte UUIDs")
    if sorted(rows) != sorted((m[1], m[2], m[3], m[4]) for m in MEASUREMENTS):
        raise CaptureAbort("/measurements: Messungen weichen von den 9 bestaetigten ab")


def check_summary(doc, uuid, title, ver, fname) -> None:
    if not isinstance(doc, dict) or not SUMMARY_KEYS_REQUIRED <= set(doc):
        raise CaptureAbort(f"{uuid}: Summary-Pflichtfelder fehlen")
    vals = (doc["uuid"], doc["title"], doc["rewVersion"], doc["containingFileName"])
    if not all(isinstance(x, str) for x in vals):
        raise CaptureAbort(f"{uuid}: Summary-Feld ist kein String")
    if vals != (uuid, title, ver, fname):
        raise CaptureAbort(f"{uuid}: Summary-Identitaet weicht ab")


def check_distortion(doc, unit: str, title: str) -> list:
    if not isinstance(doc, dict) or set(doc) != DISTORTION_KEYS:
        raise CaptureAbort(f"{title}/{unit}: unerwartete Struktur")
    if doc["type"] != TYPE or doc["measurement"] != title or doc["columnHeaders"] != HEADERS[unit]:
        raise CaptureAbort(f"{title}/{unit}: Typ/Titel/Spaltenkoepfe weichen ab")
    rows = doc["data"]
    if not isinstance(rows, list) or not rows or not all(isinstance(r, list) for r in rows):
        raise CaptureAbort(f"{title}/{unit}: data ist kein Zeilen-Array")
    prev = None
    for r in rows:
        if not 4 <= len(r) <= 12 or not all(_finite_number(x) for x in r):
            raise CaptureAbort(f"{title}/{unit}: ungueltige Zeile")
        if r[0] <= 0 or (prev is not None and r[0] <= prev):
            raise CaptureAbort(f"{title}/{unit}: Frequenzen nicht streng steigend/positiv")
        prev = r[0]
    return rows


def validate(entry: dict, doc, state: dict) -> None:
    """Fachliche Pruefung. Wirft CaptureAbort/TypeError/ValueError/OverflowError bei Fehlern."""
    kind, uuid = entry["kind"], entry["uuid"]
    if kind == "version":
        check_version(doc)
    elif kind == "measurement_list":
        check_measurement_list(doc)
    elif kind == "summary":
        m = _measurement(uuid)
        check_summary(doc, uuid, m[2], m[3], m[4])
    else:
        unit = kind.split("_", 1)[1]
        title = _measurement(uuid)[2]
        rows = check_distortion(doc, unit, title)
        state["rows"].setdefault(uuid, {})[unit] = rows
        if unit == "percent":
            a = state["rows"].get(uuid, {}).get("dBFS")
            if (
                a is None
                or [r[0] for r in a] != [r[0] for r in rows]
                or [len(r) for r in a] != [len(r) for r in rows]
            ):
                raise CaptureAbort(f"{uuid}: dBFS/percent nicht deckungsgleich (UNIT_MISMATCH)")


def new_entry(seq: int, kind: str, uuid, path: str, storage: str, stem: str) -> dict:
    return {
        "seq": seq,
        "kind": kind,
        "uuid": uuid,
        "request_path": path,
        "storage": storage,
        "stem": stem,
        "request_status": "NOT_EXECUTED",
        "write_status": "PENDING",
        "meta_status": "PENDING",
        "transport_status": "PENDING",
        "validation_status": "PENDING",
        "git_copy_status": "PENDING",
        "status_conflicts": [],
    }


def is_git_candidate(e: dict) -> bool:
    return (
        e["storage"] == "git_candidate"
        and e["kind"] in GIT_CANDIDATE_KINDS
        and e["request_path"] in GIT_CANDIDATE_PATHS
    )


def plan() -> list[dict]:
    """Die 29 geplanten Requests. Abbruch (CaptureAbort) vor jedem Request bei Abweichung."""
    specs: list[tuple[str, str | None, str, str, str]] = [
        ("version", None, "/version", "git_candidate", "00_version"),
        ("measurement_list", None, "/measurements", "local_only", "00_measurements"),
    ]
    for nr, uuid, *_ in MEASUREMENTS:
        stem = f"{nr:02d}_{uuid}"
        specs.append(("summary", uuid, f"/measurements/{uuid}", "local_only", f"{stem}_summary"))
        for unit in ("dBFS", "percent"):
            specs.append(
                (
                    f"distortion_{unit}",
                    uuid,
                    _distortion_path(uuid, unit),
                    "git_candidate",
                    f"{stem}_distortion_{unit}",
                )
            )
    if len(specs) != 29 or len({s[2] for s in specs}) != 29:
        raise CaptureAbort("Plan: 29 eindeutige Requests erwartet")
    if sum(s[3] == "git_candidate" for s in specs) != 19:
        raise CaptureAbort("Plan: 19 Git-Kandidaten erwartet")
    for kind, _uuid, path, storage, _stem in specs:
        if path not in ALLOWED_REQUEST_PATHS:
            raise CaptureAbort(f"Plan: Pfad nicht erlaubt: {path}")
        git_kind = kind in GIT_CANDIDATE_KINDS and path in GIT_CANDIDATE_PATHS
        if (storage == "git_candidate") != git_kind:
            raise CaptureAbort(f"Plan: Ablagekennzeichnung inkonsistent: {kind}")
        if kind in LOCAL_ONLY_KINDS and storage != "local_only":
            raise CaptureAbort(f"Plan: lokale Art mit falscher Ablage: {kind}")
    return [new_entry(i + 1, *s) for i, s in enumerate(specs)]


def _totals(rows_by_uuid: dict) -> dict:
    totals = dict.fromkeys(EXPECTED_COUNTS, 0)
    for per_unit in rows_by_uuid.values():
        a = per_unit["dBFS"]
        totals["rows"] += len(a)
        totals["noise_values"] += len(a)
        totals["rows_with_harmonics"] += sum(len(x) > 4 for x in a)
        totals["hn_values"] += sum(len(x) - 4 for x in a)
    return totals


def run_request(entry: dict, root: Path, journal: Journal, state: dict) -> None:
    """Pipeline Schritt 1-7 fuer einen Request. Erwartete Abbrueche: CaptureAbort."""
    seq, path = entry["seq"], entry["request_path"]
    set_status(entry, "request_status", "SENT")  # journalisiert, VOR dem Senden
    journal.log(event="request", seq=seq, path=path)
    try:
        body = fetch(entry)
    except Exception:
        if entry["request_status"] == "SENT":
            set_status(entry, "request_status", "FETCH_EXCEPTION")
        raise
    journal.log(event="response", seq=seq, request_status=entry["request_status"],
                http_status=entry.get("http_status"), byte_length=entry.get("byte_length"),
                raw_sha256=entry.get("raw_sha256"), final_url=entry.get("final_url"),
                partial_body=entry.get("partial_body", False), error=entry.get("error"))

    if body is None:  # keine Antwort: nichts zu speichern oder zu pruefen
        set_status(entry, "write_status", "NOT_APPLICABLE")
        set_status(entry, "meta_status", "NOT_APPLICABLE")
        set_status(entry, "transport_status", "NOT_APPLICABLE")
        entry["validation_error"] = sanitize(f"keine Antwort: {entry['request_status']}")
        set_status(entry, "validation_status", "TRANSPORT_FAILED")
        journal.log(
            event="validation", seq=seq, result="TRANSPORT_FAILED", detail=entry["validation_error"]
        )
        raise CaptureAbort(f"{path}: {entry['request_status']}")

    # Schritt 3: Transportpruefung (rein, ohne Parsing) waehlt den Ablageordner
    ok, reason = transport_check(entry, body)
    folder = state["dirs"]["originals"] if ok else state["dirs"]["error_responses"]

    # Schritt 4: Speichern, Zuruecklesen, Metadaten
    try:
        store(entry, body, root, folder)
    except Exception:
        if entry["write_status"] == "PENDING":
            set_status(entry, "write_status", "STORE_EXCEPTION")
        raise
    journal.log(
        event="store",
        seq=seq,
        write_status=entry["write_status"],
        meta_status=entry["meta_status"],
        stored_in=entry.get("stored_in"),
        body_file=entry.get("body_file"),
        meta_file=entry.get("meta_file"),
        write_error=entry.get("write_error"),
        meta_error=entry.get("meta_error"),
        bytes_on_disk=entry.get("bytes_on_disk"),
    )

    # Schritt 5: Transportstatus erst nach der Speicherung
    if ok and not (
        entry["write_status"] == "WRITTEN_VERIFIED" and entry["meta_status"] == "WRITTEN"
    ):
        ok = False
        reason = f"Speicherung nicht verifiziert ({entry['write_status']}/{entry['meta_status']})"
    set_status(entry, "transport_status", "OK" if ok else "FAILED")
    if not ok:
        entry["transport_error"] = sanitize(reason)
        entry["validation_error"] = entry["transport_error"]
        set_status(entry, "validation_status", "TRANSPORT_FAILED")
        journal.log(
            event="validation", seq=seq, result="TRANSPORT_FAILED", detail=entry["validation_error"]
        )
        raise CaptureAbort(f"{path}: {reason}")

    # Schritt 6: JSON aus der GESPEICHERTEN Datei; Rohbytes bleiben unveraendert
    try:
        raw = (root / entry["body_file"]).read_bytes()
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs_no_dup)
    except (ValueError, OSError, RecursionError) as e:
        entry["validation_error"] = _err(e, "json_parse")
        set_status(entry, "validation_status", "JSON_ERROR")
        journal.log(
            event="validation", seq=seq, result="JSON_ERROR", detail=entry["validation_error"]
        )
        raise CaptureAbort(f"{path}: JSON nicht lesbar") from None

    # Schritt 7: fachliche Pruefung
    try:
        validate(entry, doc, state)
    except CaptureAbort as e:
        entry["validation_error"] = sanitize(str(e))
        set_status(entry, "validation_status", "FAILED")
        journal.log(event="validation", seq=seq, result="FAILED", detail=entry["validation_error"])
        raise CaptureAbort(f"{path}: {entry['validation_error']}") from None
    except (TypeError, ValueError, OverflowError) as e:
        entry["validation_error"] = _err(e, "validate")
        set_status(entry, "validation_status", "FAILED")
        journal.log(event="validation", seq=seq, result="FAILED", detail=entry["validation_error"])
        raise CaptureAbort(f"{path}: Validierung {type(e).__name__}") from None
    set_status(entry, "validation_status", "OK")
    journal.log(event="validation", seq=seq, result="OK")


def _copy_verified(e: dict, root: Path, dest_dir: Path) -> None:
    """Byte-identische Kopie aus originals/ in git_candidates/; verifiziert zurueckgelesen."""
    data = (root / e["body_file"]).read_bytes()
    if len(data) != e["byte_length"] or hashlib.sha256(data).hexdigest() != e["raw_sha256"]:
        raise CaptureAbort("Original weicht vom gespeicherten Hash ab")
    dst = dest_dir / Path(e["body_file"]).name
    with open(dst, "xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    back = dst.read_bytes()
    if len(back) != e["byte_length"] or hashlib.sha256(back).hexdigest() != e["raw_sha256"]:
        raise CaptureAbort("Kopie nicht verifiziert")
    e["copy_file"] = dst.relative_to(root).as_posix()


def phase2_git_copies(entries: list, root: Path, journal: Journal) -> None:
    """Phase 2: nur die 19 doppelt freigegebenen Git-Kandidaten werden kopiert."""
    for e in entries:
        if e["kind"] in LOCAL_ONLY_KINDS:
            set_status(e, "git_copy_status", "NOT_APPLICABLE")
    dest_dir = root / "git_candidates"
    dest_dir.mkdir(exist_ok=False)
    for e in entries:
        if not is_git_candidate(e):
            continue
        if not (
            e["transport_status"] == "OK"
            and e["validation_status"] == "OK"
            and e["stored_in"] == "originals"
        ):
            set_status(e, "git_copy_status", "NOT_COPIED_INVALID")
            continue
        try:
            _copy_verified(e, root, dest_dir)
        except (OSError, CaptureAbort) as ex:
            e["copy_error"] = _err(ex, "git_copy")
            set_status(e, "git_copy_status", "COPY_FAILED")
            journal.log(
                event="git_copy", seq=e["seq"], result="COPY_FAILED", detail=e["copy_error"]
            )
            raise CaptureAbort(f"Kopie fehlgeschlagen (seq {e['seq']})") from None
        set_status(e, "git_copy_status", "COPIED_VERIFIED")
        journal.log(
            event="git_copy", seq=e["seq"], result="COPIED_VERIFIED", copy_file=e["copy_file"]
        )
        if journal.errors:
            raise CaptureAbort(f"Journal-Schreibfehler ({len(journal.errors)} Fehler)")


def run_capture(entries: list, root: Path, journal: Journal, state: dict) -> str:
    """Phase 1 (alle 29 Requests), Plausibilitaet, Phase 2. Leerer Rueckgabewert = Phasen
    erfolgreich.
    """
    for e in entries:
        try:
            run_request(e, root, journal, state)
            if journal.errors:
                raise CaptureAbort(f"Journal-Schreibfehler ({len(journal.errors)} Fehler)")
        except CaptureAbort as ex:
            return sanitize(str(ex))
        except Exception as ex:  # unerwartet: nie als Erfolg werten
            e["unexpected_error"] = _err(ex, "run_request")
            return "UNERWARTET: " + type(ex).__name__
    try:
        totals = _totals(state["rows"])
        journal.log(event="plausibility", totals=totals, expected=EXPECTED_COUNTS)
        state["plausibility_ok"] = totals == EXPECTED_COUNTS
        if not state["plausibility_ok"]:
            raise CaptureAbort(f"Plausibilitaet: {totals} != {EXPECTED_COUNTS}")
        phase2_git_copies(entries, root, journal)
        if journal.errors:
            raise CaptureAbort(f"Journal-Schreibfehler ({len(journal.errors)} Fehler)")
    except CaptureAbort as ex:
        return sanitize(str(ex))
    except Exception as ex:
        state["reason_error"] = _err(ex, "run_capture")
        return "UNERWARTET: " + type(ex).__name__
    return ""


# ---------------------------------------------------------------------------
# Abschluss: Statusauflosung, Konsistenz, Gesamtstatus, Manifest
# ---------------------------------------------------------------------------
def _pend(e: dict, field: str, value: str) -> None:
    if e[field] == "PENDING":
        set_status(e, field, value)


def _resolve(e: dict) -> None:
    """Loest alle offenen Werte nach der Abschlussmatrix auf (ausschliesslich ueber set_status)."""
    local = e["kind"] in LOCAL_ONLY_KINDS
    git_skip = "NOT_APPLICABLE" if local else None
    req = e["request_status"]
    if req == "NOT_EXECUTED":
        for f in ("write_status", "meta_status", "transport_status"):
            _pend(e, f, "NOT_APPLICABLE")
        _pend(e, "validation_status", "SKIPPED_AFTER_ABORT")
        _pend(e, "git_copy_status", git_skip or "SKIPPED_AFTER_ABORT")
    elif req == "SENT":
        set_status(e, "request_status", "ABORTED_UNEXPECTED")
        for f in ("write_status", "meta_status", "transport_status", "validation_status"):
            _pend(e, f, "ABORTED_UNEXPECTED")
        _pend(e, "git_copy_status", git_skip or "SKIPPED_AFTER_ABORT")
    else:
        body_received = e.get("raw_sha256") is not None
        for f in ("write_status", "meta_status"):
            _pend(e, f, "ABORTED_UNEXPECTED" if body_received else "NOT_APPLICABLE")
        for f in ("transport_status", "validation_status"):
            _pend(e, f, "ABORTED_UNEXPECTED")
        if local:
            _pend(e, "git_copy_status", "NOT_APPLICABLE")
        else:
            invalid = e["transport_status"] != "OK" or e["validation_status"] != "OK"
            _pend(e, "git_copy_status", "NOT_COPIED_INVALID" if invalid else "SKIPPED_AFTER_ABORT")


def _consistency(e: dict) -> list[str]:
    seq = e["seq"]
    out = [
        f"seq {seq}: {f} unaufgeloest ({e[f]})"
        for f in ("request_status", *STATUS_FIELDS)
        if e[f] in ("PENDING", "SENT", "NOT_RUN")
    ]
    if e["git_copy_status"] == "COPIED_VERIFIED" and not (
        is_git_candidate(e) and e["transport_status"] == "OK" and e["validation_status"] == "OK"
    ):
        out.append(f"seq {seq}: COPIED_VERIFIED ohne gueltige Voraussetzungen")
    if e["kind"] in LOCAL_ONLY_KINDS and e["git_copy_status"] != "NOT_APPLICABLE":
        out.append(f"seq {seq}: lokale Art mit git_copy {e['git_copy_status']}")
    if e["validation_status"] == "OK" and not (
        e["write_status"] == "WRITTEN_VERIFIED"
        and e["meta_status"] == "WRITTEN"
        and e["transport_status"] == "OK"
    ):
        out.append(f"seq {seq}: validation OK ohne verifizierte Speicherung/Transport")
    out += [f"seq {seq}: Statuskonflikt {c}" for c in e["status_conflicts"]]
    return out


def finalize_statuses(entries: list) -> list[str]:
    """Loest alle offenen Werte auf und liefert die gefundenen Inkonsistenzen."""
    problems: list[str] = []
    for e in entries:
        try:
            _resolve(e)
        except CaptureAbort as ex:
            problems.append(f"seq {e['seq']}: Abschlussfehler: {ex}")
    for e in entries:
        problems += _consistency(e)
    return problems


def overall_status(entries: list, inconsistencies: list, journal_errors: list,
                   plausibility_ok: bool, manifest_ok: bool | None = None) -> str:
    """Einzige Stelle, die COMPLETE vergibt."""
    if inconsistencies or journal_errors or not plausibility_ok or manifest_ok is False:
        return "ABORTED"
    if len(entries) != 29:
        return "ABORTED"
    git_n = local_n = 0
    for e in entries:
        if (e["request_status"], e["write_status"], e["meta_status"],
                e["transport_status"], e["validation_status"]) != (
                "RESPONSE_RECEIVED", "WRITTEN_VERIFIED", "WRITTEN", "OK", "OK"):
            return "ABORTED"
        if is_git_candidate(e):
            if e["git_copy_status"] != "COPIED_VERIFIED":
                return "ABORTED"
            git_n += 1
        elif e["kind"] in LOCAL_ONLY_KINDS and e["storage"] == "local_only":
            if e["git_copy_status"] != "NOT_APPLICABLE":
                return "ABORTED"
            local_n += 1
        else:
            return "ABORTED"
    if (git_n, local_n) != (19, 10):
        return "ABORTED"
    return "COMPLETE"


def _write_json_verified(path: Path, obj) -> str:
    """Exklusiv schreiben, zuruecklesen, parsen, Hash pruefen. Liefert den SHA-256 der Datei."""
    data = (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    digest = hashlib.sha256(data).hexdigest()
    with open(path, "xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    back = path.read_bytes()
    json.loads(back.decode("utf-8"))
    if hashlib.sha256(back).hexdigest() != digest:
        raise OSError("Ruecklese-Hash weicht ab")
    return digest


def _redact_fields(obj, ctx: str, hits: list):
    """Kopie von obj: jede Zeichenkette mit Pfadfund (Schluessel ebenso) und jeder request_path
    ausserhalb der Allowlist wird durch "<REDACTED>" ersetzt; Fundstellen landen in hits.
    Alle uebrigen Felder und Eintraege bleiben erhalten."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            key = k
            if isinstance(k, str) and _path_spans(k):
                key = "<REDACTED>"
                hits.append(f"{ctx}.<key>")
            if k == "request_path":
                if isinstance(v, str) and v in ALLOWED_REQUEST_PATHS:
                    out[key] = v
                else:
                    hits.append(f"{ctx}.request_path")
                    out[key] = "<REDACTED>"
                continue
            out[key] = _redact_fields(v, f"{ctx}.{k}", hits)
        return out
    if isinstance(obj, list):
        return [_redact_fields(v, f"{ctx}[{i}]", hits) for i, v in enumerate(obj)]
    if isinstance(obj, str) and _path_spans(obj):
        hits.append(ctx)
        return "<REDACTED>"
    return obj


def write_manifest(root: Path, manifest: dict, journal: Journal | None) -> tuple[str, str, bool]:
    """Primaeres Manifest; bei Fehler manifest.fallback.json mit Status ABORTED. Nichts wird
    geloescht.
    Bei Pfadfund feldweise Redaktion (Status ABORTED). Liefert (Dateiname, verifizierter SHA-256,
    redaktiert) oder ("", "", redaktiert)."""
    hits: list = []
    redacted_doc = _redact_fields(manifest, "manifest", hits)
    redacted = bool(hits)
    if redacted:
        manifest = {**redacted_doc, "status": "ABORTED",
                    "reason": "ABS_PATH_REDACTED: " + str(redacted_doc.get("reason", "")),
                    "abs_path_fields": hits}
    for name in ("manifest.json", "manifest.fallback.json"):
        if name == "manifest.json":
            doc = manifest
        else:
            doc = {**manifest, "status": "ABORTED",
                   "reason": "MANIFEST_PRIMARY_FAILED: " + str(manifest.get("reason", ""))}
        try:
            digest = _write_json_verified(root / name, doc)
            _jlog(journal, event="manifest_written", file=name, sha256=digest, status=doc["status"])
            return name, digest, redacted
        except (OSError, ValueError, TypeError) as e:
            _jlog(journal, event="manifest_failed", file=name, error=_err(e, "manifest_write"),
                  note="Datei kann unvollstaendig vorliegen; wird nicht geloescht")
    return "", "", redacted


def _status_view(e: dict) -> dict:
    return {f: e[f] for f in ("request_status", *STATUS_FIELDS)}


def _parse_args(argv):
    ap = argparse.ArgumentParser(
        description="GET-only-Erfassung der REW-Rohantworten (Entwurf, nicht freigegeben)."
    )
    ap.add_argument(
        "--local-root",
        type=lambda s: Path(s).resolve(),
        default=None,
        help="Ablageort ausserhalb des Repositorys (Standard: <Repo>-local/fixtures)",
    )
    return ap.parse_args(argv)


def main(argv=None) -> int:
    global LOCAL_ROOT, _ACTIVE_JOURNAL
    args = _parse_args(argv)
    LOCAL_ROOT = args.local_root if args.local_root is not None else DEFAULT_LOCAL_ROOT

    # Vorab-Pruefungen: vor jedem Request
    if LOCAL_ROOT == REPO or REPO in LOCAL_ROOT.parents:
        print("ABBRUCH: Ablageort liegt im Projekt-Repository")
        return 2
    if inside_git_worktree(LOCAL_ROOT) is not False:
        print("ABBRUCH: Ablageort liegt in einem Git-Arbeitsbaum oder Pruefung nicht moeglich")
        return 2
    try:
        entries = plan()
    except CaptureAbort as ex:
        print("ABBRUCH vor dem ersten Request:", sanitize(str(ex)))
        return 2

    capture_id = "capture_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    root = LOCAL_ROOT / capture_id
    try:
        root.mkdir(parents=True, exist_ok=False)  # neue Erfassung, nie ueberschreiben
    except OSError as ex:
        print(
            "ABBRUCH vor dem ersten Request:",
            json.dumps(_err(ex, "preflight_mkdir"), ensure_ascii=False),
        )
        return 2

    state: dict = {"rows": {}, "plausibility_ok": False, "dirs": {}}
    journal: Journal | None = None
    run_result, reason, interrupted = "ABORTED", "", False
    reason_error = None
    started = now()
    try:
        state["dirs"] = {"originals": root / "originals",
                         "error_responses": root / "originals" / "error_responses"}
        state["dirs"]["originals"].mkdir(exist_ok=False)
        state["dirs"]["error_responses"].mkdir(exist_ok=False)
        if inside_git_worktree(root) is not False:  # nach dem Anlegen erneut pruefen
            raise CaptureAbort("Erfassungsordner in Git-Arbeitsbaum oder Pruefung nicht moeglich")
        journal = Journal(root / "journal.jsonl")
        _ACTIVE_JOURNAL = journal
        journal.log(event="capture_started", capture_id=capture_id, planned=len(entries))
        reason = run_capture(entries, root, journal, state)
        run_result = "ABORTED" if reason else "DONE"
    except KeyboardInterrupt:
        interrupted = True
        reason = "ABGEBROCHEN (KeyboardInterrupt)"
    except CaptureAbort as ex:
        reason = sanitize(str(ex))
    except OSError as ex:
        reason = "Ablage fehlgeschlagen: " + type(ex).__name__
        reason_error = _err(ex, "capture_setup")
    except Exception as ex:
        reason = "UNERWARTET: " + type(ex).__name__
        reason_error = _err(ex, "capture_setup")

    if reason_error is None:
        reason_error = state.get("reason_error")
    # Abschluss (immer): Status auflosen, schliessen, Manifest
    inconsistencies = finalize_statuses(entries)
    for e in entries:
        _jlog(journal, event="finalize", seq=e["seq"], **_status_view(e))
    _jlog(
        journal,
        event="capture_finished",
        run_result=run_result,
        reason=reason,
        interrupted=interrupted,
    )
    if journal is not None:
        journal.close()  # Schliessfehler landen in journal.errors -> Manifest
    _ACTIVE_JOURNAL = None
    journal_errors = list(journal.errors) if journal is not None else ["Journal nicht angelegt"]
    overall = overall_status(entries, inconsistencies, journal_errors, state["plausibility_ok"])
    verified = sum(e["write_status"] == "WRITTEN_VERIFIED" for e in entries)
    # Das Manifest selbst traegt nie "COMPLETE"; die Vollstaendigkeit belegt erst
    # capture_complete.json.
    manifest_status = "PENDING_CONFIRMATION" if overall == "COMPLETE" else overall
    manifest = {
        "capture_id": capture_id,
        "status": manifest_status,
        "reason": reason,
        "run_result": run_result,
        "interrupted": interrupted,
        "started_at_utc": started,
        "finished_at_utc": now(),
        "base_url": BASE,
        "ppo": PPO,
        "python": sys.version.split()[0],
        "planned": len(entries),
        "received": sum(e["request_status"] == "RESPONSE_RECEIVED" for e in entries),
        "verified": verified,
        "inconsistencies": inconsistencies,
        "reason_error": reason_error,
        "journal_errors": journal_errors,
        "journal_note": (
            "Ereignisse zum Schreiben des Manifests werden danach im Anhaengemodus an das "
            "Journal angefuegt. Fehler beim Wiederoeffnen des Journals oder beim Protokollieren "
            "der Manifest-Ereignisse verhindern den Abschlussmarker (kein COMPLETE). Nur auf der "
            "Konsole sichtbar bleiben Fehler beim Protokollieren von completion_marker_written "
            "und beim abschliessenden Schliessen des Journals."
        ),
        "responses": entries,
    }
    n_before = len(journal_errors)
    if journal is not None:
        journal.reopen_append()
    manifest_file, manifest_sha, manifest_redacted = write_manifest(root, manifest, journal)
    marker_file = ""
    if (
        overall == "COMPLETE"
        and manifest_file == "manifest.json"
        and not manifest_redacted
        and not (journal is not None and journal.errors[n_before:])
    ):
        try:  # einziger Ort fuer capture_complete.json; nur nach verifiziertem Primaer-Manifest
            _write_json_verified(
                root / "capture_complete.json",
                {
                    "capture_id": capture_id,
                    "status": "COMPLETE",
                    "manifest_file": "manifest.json",
                    "manifest_sha256": manifest_sha,
                },
            )
            marker_file = "capture_complete.json"
            _jlog(
                journal,
                event="completion_marker_written",
                file=marker_file,
                manifest_sha256=manifest_sha,
            )
        except (OSError, ValueError, TypeError) as e:
            _jlog(journal, event="completion_marker_failed", error=_err(e, "marker_write"))
    final = "COMPLETE" if marker_file else "ABORTED"
    if journal is not None:
        journal.close()
    late = journal.errors[n_before:] if journal is not None else []
    if late:
        print(
            "Journal-Fehler nach dem Manifest (nicht im Manifest enthalten):",
            len(late),
            "Eintraege:",
            json.dumps(late, ensure_ascii=False),
        )
    print(
        final,
        "|",
        reason or "-",
        "|",
        f"{verified}/{len(entries)} verifiziert",
        "|",
        capture_id,
        "|",
        manifest_file or "MANIFEST FEHLT",
        "|",
        marker_file or "KEIN ABSCHLUSSMARKER",
    )
    if interrupted:
        return 130
    if final == "COMPLETE":
        return 0
    if all(e["request_status"] == "NOT_EXECUTED" for e in entries):
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
