"""Stufe 2b: Live-GET-Adapter für die lokale REW-API (Festlegung, siehe docs/DECISIONS.md).

Nur ``GET`` auf 127.0.0.1, fester Timeout, Weiterleitungen werden abgelehnt, Proxys
werden nicht benutzt, Antworten sind je Datei auf 5 MiB begrenzt. Die Bytes bleiben unverändert
und werden über ``RawResponse.from_bytes`` mit ``source_kind="rew_api"`` gehasht. Danach prüft
``assemble_measurement`` die Zuordnung, wie bei der Dateiquelle.
"""

from __future__ import annotations

import http.client
import urllib.error
import urllib.request

from ..exceptions import (
    ApiRedirectRejectedError,
    ApiUnavailableError,
    FileTooLargeError,
    InvalidValueError,
)
from ..parsers import check_http_status
from ..parsers.measurements import _UUID
from ..provenance import RawResponse
from .assemble import ROLES, assemble_measurement
from .file_loader import MAX_FILE_BYTES, _endpoint_paths, _now_utc

HOST = "127.0.0.1"
DEFAULT_PORT = 4735
TIMEOUT_S = 10.0


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Bricht jede Weiterleitung mit einem eigenen Fehlercode ab."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401 - urllib-Signatur
        raise ApiRedirectRejectedError()


def _default_opener():
    # ProxyHandler({}) schaltet Proxys ab, damit die Anfrage nur an 127.0.0.1 geht.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def _read_body(response, limit: int) -> bytes:
    """Auch bei begrenztem read() eine vorzeitig beendete Übertragung erkennen."""
    body = response.read(limit + 1)
    if len(body) > limit:
        raise FileTooLargeError()
    # HTTPResponse.read(n) kann bei vorzeitigem EOF ohne IncompleteRead zurückkehren.
    # Bei chunked prüft http.client die Blöcke. Ohne Längenangabe gilt sonst EOF.
    headers = getattr(response, "headers", None) or {}
    lengths = [v for k, v in headers.items() if k.lower() == "content-length"]
    if lengths:
        if any(k.lower() == "transfer-encoding" for k in headers):
            raise ApiUnavailableError()
        for field in lengths:
            for value in field.split(","):
                digits = value.strip(" \t")
                if not digits or (digits.lstrip("0") or "0") != str(len(body)):
                    raise ApiUnavailableError()
    return body


def _send(opener, url: str, limit: int) -> tuple[int, bytes]:
    """Eine GET-Anfrage. Liefert Status und Bytes; Fehler ohne URL oder Antworttext."""
    request = urllib.request.Request(url, method="GET")
    try:
        with opener.open(request, timeout=TIMEOUT_S) as resp:
            status = resp.status
            body = _read_body(resp, limit)
    except urllib.error.HTTPError as exc:
        try:
            status = exc.code
            if 300 <= status < 400:  # 3xx ohne Location erreicht redirect_request nicht
                raise ApiRedirectRejectedError()
            body = _read_body(exc, limit)
        except (OSError, http.client.HTTPException):
            raise ApiUnavailableError() from None
        finally:
            exc.close()
    except (urllib.error.URLError, OSError, http.client.HTTPException):  # TimeoutError ist OSError
        raise ApiUnavailableError() from None
    return status, body


def fetch_measurement(uuid: str, *, port: int = DEFAULT_PORT, opener=None):
    """Lädt die fünf Antworten einer Messung per GET und liefert die ``DistortionCurve``.

    ``opener`` dient den Tests; ohne Angabe wird ein Opener ohne Proxy und ohne Weiterleitung
    benutzt.
    """
    if not isinstance(uuid, str) or not _UUID.fullmatch(uuid):
        raise InvalidValueError("UUID-Format ungültig")
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise InvalidValueError("Port ungültig")
    if opener is None:
        opener = _default_opener()
    base = f"http://{HOST}:{port}"
    paths = _endpoint_paths(uuid)
    responses: dict[str, RawResponse] = {}
    for role in ROLES:
        status, body = _send(opener, base + paths[role], MAX_FILE_BYTES)
        check_http_status(
            status, body
        )  # vor dem Parsen; 404 mit message ergibt MEASUREMENT_NOT_FOUND
        responses[role] = RawResponse.from_bytes(
            paths[role], status, _now_utc(), body, source_kind="rew_api"
        )
    return assemble_measurement(responses, uuid=uuid)
