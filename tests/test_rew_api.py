"""Stufe 2b: Live-GET-Adapter, offline mit gefälschtem Opener (kein REW, kein Netzwerk)."""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import urllib.error
import urllib.request

import pytest
from rew_distortion.exceptions import InvalidValueError, RewDistortionError
from rew_distortion.sources.file_loader import MAX_FILE_BYTES, _endpoint_paths, load_file_curve
from rew_distortion.sources.rew_api import (
    DEFAULT_PORT,
    _default_opener,
    _NoRedirect,
    fetch_measurement,
)

from synthetic import SYNTH_UUID, distortion_bytes, summary_bytes

U = SYNTH_UUID
BASE = f"http://127.0.0.1:{DEFAULT_PORT}"
VERSION = b'{"message": "5.40 Beta 135 API 0.9.8"}'
LIST = json.dumps({"1": {"uuid": U, "title": "synthetisch"}}).encode("utf-8")
ROWS_DBFS = [[20.0, -6.0, -40.0, -80.0, -41.0], [1000.0, -6.0, -40.0, -80.0, -42.0]]
ROWS_PCT = [[20.0, -6.0, 1.0, 0.01, 0.9], [1000.0, -6.0, 1.0, 0.01, 0.8]]


def _bodies() -> dict[str, bytes]:
    return {
        "version": VERSION,
        "measurement_list": LIST,
        "summary": summary_bytes(),
        "distortion_dbfs": distortion_bytes(ROWS_DBFS, "dBFS"),
        "distortion_pct": distortion_bytes(ROWS_PCT, "percent"),
    }


class FakeResponse:
    def __init__(self, status: int, body: bytes):
        self.status = status
        self._body = body

    def read(self, n: int = -1) -> bytes:
        return self._body if n < 0 else self._body[:n]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeOpener:
    """Zeichnet jede Anfrage auf und antwortet über eine Tabelle URL → Antwort oder Ausnahme."""

    def __init__(self, table: dict):
        self.table = table
        self.requests: list[tuple[str, str, float]] = []

    def open(self, request, timeout=None):
        self.requests.append((request.get_method(), request.full_url, timeout))
        val = self.table[request.full_url]
        if isinstance(val, BaseException):
            raise val
        if isinstance(val, FakeResponse):
            return val
        status, body = val
        return FakeResponse(status, body)


def make_table(overrides: dict | None = None) -> dict:
    bodies = _bodies()
    paths = _endpoint_paths(U)
    table = {BASE + paths[role]: (200, bodies[role]) for role in bodies}
    for role, val in (overrides or {}).items():
        table[BASE + paths[role]] = val
    return table


def _code(exc_info) -> str:
    return exc_info.value.code


def test_only_get_and_exact_urls_on_loopback():
    opener = FakeOpener(make_table())
    fetch_measurement(U, opener=opener)
    methods = {m for m, _, _ in opener.requests}
    assert methods == {"GET"}
    assert [u for _, u, _ in opener.requests] == [BASE + p for p in _endpoint_paths(U).values()]
    assert all(t == 10.0 for _, _, t in opener.requests)


def test_fetch_equals_file_source_on_identical_bytes(tmp_path):
    bodies = _bodies()
    files = {"version": "version.json", "measurement_list": "list.json", "summary": "summary.json",
             "distortion_dbfs": "dbfs.json", "distortion_pct": "pct.json"}
    for role, name in files.items():
        (tmp_path / name).write_bytes(bodies[role])
    manifest = {"uuid": U, "responses": {role: {"file": name} for role, name in files.items()}}
    (tmp_path / "manifest.json").write_bytes(json.dumps(manifest).encode("utf-8"))
    file_curve = load_file_curve(tmp_path)
    api_curve = fetch_measurement(U, opener=FakeOpener(make_table()))
    assert api_curve.ref == file_curve.ref
    assert api_curve.points == file_curve.points
    assert api_curve.source.raw_version.source_kind == "rew_api"
    assert api_curve.source.raw_version.http_status == 200


def test_hash_is_over_unchanged_bytes_crlf_kept():
    crlf = VERSION.replace(b", ", b",\r\n")
    opener = FakeOpener(make_table({"version": (200, crlf)}))
    curve = fetch_measurement(U, opener=opener)
    assert curve.source.raw_version.raw_sha256 == hashlib.sha256(crlf).hexdigest()


def test_404_with_message_is_measurement_not_found():
    opener = FakeOpener(make_table({"summary": (404, b'{"message": "nicht gefunden"}')}))
    with pytest.raises(RewDistortionError) as exc:
        fetch_measurement(U, opener=opener)
    assert _code(exc) == "MEASUREMENT_NOT_FOUND"


def test_404_without_message_is_layout_error():
    opener = FakeOpener(make_table({"summary": (404, b"{}")}))
    with pytest.raises(RewDistortionError) as exc:
        fetch_measurement(U, opener=opener)
    assert _code(exc) == "INVALID_DATA_LAYOUT"


def test_500_is_http_unexpected():
    opener = FakeOpener(make_table({"version": (500, b"")}))
    with pytest.raises(RewDistortionError) as exc:
        fetch_measurement(U, opener=opener)
    assert _code(exc) == "HTTP_UNEXPECTED"


def test_timeout_is_api_unavailable_without_url_in_message():
    opener = FakeOpener(make_table({"version": TimeoutError()}))
    with pytest.raises(RewDistortionError) as exc:
        fetch_measurement(U, opener=opener)
    assert _code(exc) == "API_UNAVAILABLE"
    assert "127.0.0.1" not in str(exc.value) and U not in str(exc.value)


def test_connection_refused_is_api_unavailable():
    opener = FakeOpener(make_table({"version": urllib.error.URLError(ConnectionRefusedError())}))
    with pytest.raises(RewDistortionError) as exc:
        fetch_measurement(U, opener=opener)
    assert _code(exc) == "API_UNAVAILABLE"


def test_redirect_is_rejected_by_handler():
    handler = _NoRedirect()
    with pytest.raises(RewDistortionError) as exc:
        handler.redirect_request(None, None, 302, "Found", {}, "http://example.invalid/")
    assert _code(exc) == "API_REDIRECT_REJECTED"


def test_oversized_response_is_file_too_large():
    body = b"x" * (MAX_FILE_BYTES + 1)
    opener = FakeOpener(make_table({"version": (200, body)}))
    with pytest.raises(RewDistortionError) as exc:
        fetch_measurement(U, opener=opener)
    assert _code(exc) == "FILE_TOO_LARGE"


class BrokenBody(FakeResponse):
    def read(self, n: int = -1) -> bytes:
        raise http.client.IncompleteRead(b"")


def test_http_error_404_with_message_is_measurement_not_found():
    err = urllib.error.HTTPError(
        BASE, 404, "Not Found", {}, io.BytesIO(b'{"message": "nicht gefunden"}')
    )
    opener = FakeOpener(make_table({"summary": err}))
    with pytest.raises(RewDistortionError) as exc:
        fetch_measurement(U, opener=opener)
    assert _code(exc) == "MEASUREMENT_NOT_FOUND"


def test_http_302_without_location_is_redirect_rejected():
    err = urllib.error.HTTPError(BASE, 302, "Found", {}, io.BytesIO(b""))
    opener = FakeOpener(make_table({"version": err}))
    with pytest.raises(RewDistortionError) as exc:
        fetch_measurement(U, opener=opener)
    assert _code(exc) == "API_REDIRECT_REJECTED"


def test_incomplete_body_read_is_api_unavailable():
    opener = FakeOpener(make_table({"version": BrokenBody(200, b"")}))
    with pytest.raises(RewDistortionError) as exc:
        fetch_measurement(U, opener=opener)
    assert _code(exc) == "API_UNAVAILABLE"


def test_port_as_string_is_rejected_before_any_request():
    opener = FakeOpener(make_table())
    with pytest.raises(InvalidValueError):
        fetch_measurement(U, port="1@evil.com", opener=opener)
    assert opener.requests == []


def test_default_opener_has_no_proxy_and_no_redirect():
    opener = _default_opener()
    assert any(isinstance(h, _NoRedirect) for h in opener.handlers)
    # Ein ProxyHandler({}) ohne Einträge wird vom Opener nicht registriert: kein Proxy, auch nicht
    # aus der Umgebung.
    assert not any(isinstance(h, urllib.request.ProxyHandler) for h in opener.handlers)


def test_invalid_uuid_is_rejected_before_any_request():
    opener = FakeOpener(make_table())
    with pytest.raises(InvalidValueError):
        fetch_measurement("NICHT-EINE-UUID", opener=opener)
    assert opener.requests == []


def test_custom_port_is_used_in_all_urls():
    bodies = _bodies()
    paths = _endpoint_paths(U)
    table = {f"http://127.0.0.1:5000{paths[role]}": (200, bodies[role]) for role in bodies}
    opener = FakeOpener(table)
    fetch_measurement(U, port=5000, opener=opener)
    assert all(u.startswith("http://127.0.0.1:5000/") for _, u, _ in opener.requests)
