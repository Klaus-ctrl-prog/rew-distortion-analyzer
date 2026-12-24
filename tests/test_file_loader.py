"""Stufe 2a: lokaler Datei-Loader, Provenienz (source_kind), Assembly und Whitelist-Ausgabe.

Alles offline in ``tmp_path`` mit synthetischen Daten. Keine Rohantworten aus ``tests/fixtures/``.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
from types import SimpleNamespace

import pytest
import rew_distortion.sources.file_loader as file_loader
from rew_distortion.exceptions import RewDistortionError
from rew_distortion.provenance import RawResponse
from rew_distortion.sources.assemble import assemble_measurement
from rew_distortion.sources.file_loader import (
    _is_link_or_reparse,
    load_file_curve,
    load_file_measurement,
)
from rew_distortion.sources.public_view import public_view
from synthetic import SYNTH_UUID, TS, distortion_bytes, summary_bytes

OTHER_UUID = "00000000-0000-4000-8000-000000000002"
VERSION = b'{"message": "5.40 Beta 135 API 0.9.8"}'
LIST = json.dumps({"1": {"uuid": SYNTH_UUID, "title": "synthetisch"}}).encode("utf-8")
ROWS_DBFS = [[20.0, -6.0, -40.0, -80.0, -41.0], [1000.0, -6.0, -40.0, -80.0, -42.0]]
ROWS_PCT = [[20.0, -6.0, 1.0, 0.01, 0.9], [1000.0, -6.0, 1.0, 0.01, 0.8]]

FILES = {
    "version": "version.json",
    "measurement_list": "list.json",
    "summary": "summary.json",
    "distortion_dbfs": "dbfs.json",
    "distortion_pct": "pct.json",
}


def _bodies() -> dict[str, bytes]:
    return {
        "version": VERSION,
        "measurement_list": LIST,
        "summary": summary_bytes(),
        "distortion_dbfs": distortion_bytes(ROWS_DBFS, "dBFS"),
        "distortion_pct": distortion_bytes(ROWS_PCT, "percent"),
    }


# Feste Endpunktpfade für SYNTH_UUID (Spezifikation §2); das Manifest enthält keine Pfade mehr.
PATHS = {
    "version": "/version",
    "measurement_list": "/measurements",
    "summary": f"/measurements/{SYNTH_UUID}",
    "distortion_dbfs": f"/measurements/{SYNTH_UUID}/distortion?unit=dBFS&ppo=3",
    "distortion_pct": f"/measurements/{SYNTH_UUID}/distortion?unit=percent&ppo=3",
}


def manifest_for(uuid: str = SYNTH_UUID) -> dict:
    return {
        "uuid": uuid,
        "responses": {role: {"file": FILES[role]} for role in FILES},
    }


def write_measurement(root, *, bodies=None, manifest_doc=None) -> None:
    all_bodies = {**_bodies(), **(bodies or {})}
    for role, name in FILES.items():
        (root / name).write_bytes(all_bodies[role])
    doc = manifest_doc if manifest_doc is not None else manifest_for()
    (root / "manifest.json").write_bytes(json.dumps(doc).encode("utf-8"))


def _code(exc_info) -> str:
    return exc_info.value.code


# --- Provenienz: source_kind und http_status --------------------------------------------------

def test_file_response_has_no_http_status():
    r = RawResponse.from_bytes("/version", None, TS, b"abc", source_kind="file")
    assert r.http_status is None and r.source_kind == "file" and r.verify()


def test_default_source_kind_is_rew_api():
    assert RawResponse.from_bytes("/version", 200, TS, b"abc").source_kind == "rew_api"


def test_rew_api_response_requires_int_status():
    with pytest.raises(TypeError):
        RawResponse.from_bytes("/version", None, TS, b"abc")


def test_file_response_rejects_status():
    with pytest.raises(ValueError):
        RawResponse.from_bytes("/version", 200, TS, b"abc", source_kind="file")


def test_unknown_source_kind_rejected():
    with pytest.raises(ValueError):
        RawResponse.from_bytes("/version", 200, TS, b"abc", source_kind="http")


# --- Hash und unveränderte Bytes ----------------------------------------------------------------

def test_loader_hashes_exact_file_bytes(tmp_path):
    write_measurement(tmp_path)
    m = load_file_measurement(tmp_path)
    assert m.uuid == SYNTH_UUID
    for role, name in FILES.items():
        r = m.responses[role]
        assert r.raw_sha256 == hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()
        assert r.source_kind == "file" and r.http_status is None
        assert r.fetched_at_utc.endswith("+00:00")


def test_crlf_variant_has_different_hash(tmp_path):
    lf = b'{\n"message": "5.40 Beta 135 API 0.9.8"}'
    crlf = lf.replace(b"\n", b"\r\n")
    write_measurement(tmp_path, bodies={"version": crlf})
    r = load_file_measurement(tmp_path).responses["version"]
    assert r.raw_sha256 == hashlib.sha256(crlf).hexdigest()
    assert r.raw_sha256 != hashlib.sha256(lf).hexdigest()


def test_bom_is_rejected_as_layout_error(tmp_path):
    write_measurement(tmp_path, bodies={"version": b"\xef\xbb\xbf" + VERSION})
    with pytest.raises(RewDistortionError) as exc:
        load_file_curve(tmp_path)
    assert _code(exc) == "INVALID_DATA_LAYOUT"


# --- Gleichwertigkeit mit der API-Quelle --------------------------------------------------------

def test_file_and_api_sources_yield_identical_curve(tmp_path):
    write_measurement(tmp_path)
    file_curve = load_file_curve(tmp_path)
    api = {}
    for role, name in FILES.items():
        req = PATHS[role]
        api[role] = RawResponse.from_bytes(req, 200, TS, (tmp_path / name).read_bytes())
    api_curve = assemble_measurement(api, uuid=SYNTH_UUID)
    assert file_curve.ref == api_curve.ref
    assert file_curve.points == api_curve.points
    assert file_curve.source.ppo == 3


# --- Manifest-Struktur --------------------------------------------------------------------------

def test_missing_role_is_layout_error(tmp_path):
    doc = manifest_for()
    del doc["responses"]["summary"]
    write_measurement(tmp_path, manifest_doc=doc)
    with pytest.raises(RewDistortionError) as exc:
        load_file_measurement(tmp_path)
    assert _code(exc) == "INVALID_DATA_LAYOUT"


def test_uppercase_uuid_is_layout_error_not_mismatch(tmp_path):
    # SYNTH_UUID besteht nur aus Ziffern; hier eine UUID mit Buchstaben, damit .upper() wirkt.
    write_measurement(
        tmp_path, manifest_doc=manifest_for(uuid="0000000a-0000-4000-8000-000000000001".upper())
    )
    with pytest.raises(RewDistortionError) as exc:
        load_file_measurement(tmp_path)
    assert _code(exc) == "INVALID_DATA_LAYOUT"


# --- Pfadregeln für Dateinamen (FILE_PATH_REJECTED) ---------------------------------------------

@pytest.mark.parametrize("bad", [
    "../x.json", "..", ".", "sub/x.json", "sub\\x.json", "/abs.json", "C:x.json",
    "x.json:ads", "NUL", "con.json", "LPT1.txt", "COM¹.txt", "x\x00.json",
    "CONIN$", "CONOUT$", "conout$.txt",
    "conin$", "Conout$", "CONIN$ ", "CONIN$.", "CONIN$ .txt", "conin$.JSON",
])
def test_manifest_file_names_rejected(tmp_path, bad):
    doc = manifest_for()
    doc["responses"]["version"]["file"] = bad
    write_measurement(tmp_path, manifest_doc=doc)
    with pytest.raises(RewDistortionError) as exc:
        load_file_measurement(tmp_path)
    assert _code(exc) == "FILE_PATH_REJECTED"


# --- Größenlimits -------------------------------------------------------------------------------

def test_invalid_name_in_later_role_wins_over_earlier_file_error(tmp_path):
    # Frühere Rolle fehlt (würde FILE_UNREADABLE liefern); spätere Rolle hat einen unzulässigen
    # Namen.
    doc = manifest_for()
    doc["responses"]["distortion_pct"]["file"] = "NUL"
    write_measurement(tmp_path, manifest_doc=doc)
    (tmp_path / "version.json").unlink()
    with pytest.raises(RewDistortionError) as exc:
        load_file_measurement(tmp_path)
    assert _code(exc) == "FILE_PATH_REJECTED"


def test_response_file_too_large(tmp_path):
    write_measurement(tmp_path)
    with pytest.raises(RewDistortionError) as exc:
        load_file_measurement(tmp_path, max_file_bytes=100)
    assert _code(exc) == "FILE_TOO_LARGE"


def test_manifest_too_large(tmp_path):
    write_measurement(tmp_path)
    with pytest.raises(RewDistortionError) as exc:
        load_file_measurement(tmp_path, max_manifest_bytes=10)
    assert _code(exc) == "FILE_TOO_LARGE"


def test_total_limit_includes_manifest(tmp_path):
    write_measurement(tmp_path)
    total = sum(p.stat().st_size for p in tmp_path.iterdir())
    load_file_measurement(tmp_path, max_total_bytes=total)  # genau am Limit: erlaubt
    with pytest.raises(RewDistortionError) as exc:
        load_file_measurement(tmp_path, max_total_bytes=total - 1)
    assert _code(exc) == "FILE_TOO_LARGE"


# --- Dateitypen und Unlesbarkeit ----------------------------------------------------------------

def test_directory_as_response_file_is_not_regular(tmp_path):
    write_measurement(tmp_path)
    (tmp_path / "summary.json").unlink()
    (tmp_path / "summary.json").mkdir()
    with pytest.raises(RewDistortionError) as exc:
        load_file_measurement(tmp_path)
    assert _code(exc) == "FILE_NOT_REGULAR"


def test_symlink_is_not_regular(tmp_path):
    write_measurement(tmp_path)
    target = tmp_path / "target.json"
    target.write_bytes(summary_bytes())
    (tmp_path / "summary.json").unlink()
    try:
        os.symlink(target, tmp_path / "summary.json")
    except OSError:
        pytest.skip("Symlink-Erstellung ohne Berechtigung nicht möglich")
    with pytest.raises(RewDistortionError) as exc:
        load_file_measurement(tmp_path)
    assert _code(exc) == "FILE_NOT_REGULAR"


_REPARSE = 0x400  # FILE_ATTRIBUTE_REPARSE_POINT


def test_reparse_attribute_detected_without_symlink_privilege():
    # Gezielter Test des Reparse-Zweigs; keine Symlink-Erstellung, daher kein Skip.
    reparse = SimpleNamespace(st_mode=stat.S_IFDIR | 0o755, st_file_attributes=_REPARSE)
    regular = SimpleNamespace(st_mode=stat.S_IFREG | 0o644, st_file_attributes=0)
    assert _is_link_or_reparse(reparse) is True
    assert _is_link_or_reparse(regular) is False


def test_reparse_attribute_on_response_file_is_not_regular(tmp_path, monkeypatch):
    # Datei ohne Symlink, aber mit Reparse-Attribut in lstat: muss FILE_NOT_REGULAR ergeben.
    write_measurement(tmp_path)
    target = os.fspath(tmp_path / "summary.json")
    real_lstat = os.lstat

    def fake_lstat(path, *args, **kwargs):
        st = real_lstat(path, *args, **kwargs)
        if os.fspath(path) == target:
            return SimpleNamespace(
                st_mode=st.st_mode,
                st_file_attributes=_REPARSE,
                st_dev=st.st_dev,
                st_ino=st.st_ino,
                st_size=st.st_size,
            )
        return st

    monkeypatch.setattr(file_loader.os, "lstat", fake_lstat)
    with pytest.raises(RewDistortionError) as exc:
        load_file_measurement(tmp_path)
    assert _code(exc) == "FILE_NOT_REGULAR"


def test_symlink_pointing_outside_is_not_regular(tmp_path):
    # Link-Prüfung vor Pfadauflösung: ein Link nach außen ergibt FILE_NOT_REGULAR, nicht
    # FILE_PATH_REJECTED.
    root = tmp_path / "messung"
    root.mkdir()
    write_measurement(root)
    outside = tmp_path / "aussen.json"
    outside.write_bytes(summary_bytes())
    (root / "summary.json").unlink()
    try:
        os.symlink(outside, root / "summary.json")
    except OSError:
        pytest.skip("Symlink-Erstellung ohne Berechtigung nicht möglich")
    with pytest.raises(RewDistortionError) as exc:
        load_file_measurement(root)
    assert _code(exc) == "FILE_NOT_REGULAR"


def test_manifest_symlink_is_not_regular(tmp_path):
    root = tmp_path / "messung"
    root.mkdir()
    write_measurement(root)
    target = root / "manifest-ziel.json"
    (root / "manifest.json").rename(target)
    try:
        os.symlink(target, root / "manifest.json")
    except OSError:
        pytest.skip("Symlink-Erstellung ohne Berechtigung nicht möglich")
    with pytest.raises(RewDistortionError) as exc:
        load_file_measurement(root)
    assert _code(exc) == "FILE_NOT_REGULAR"


def test_missing_response_file_unreadable_without_path(tmp_path):
    write_measurement(tmp_path)
    (tmp_path / "version.json").unlink()
    with pytest.raises(RewDistortionError) as exc:
        load_file_measurement(tmp_path)
    assert _code(exc) == "FILE_UNREADABLE"
    assert str(tmp_path) not in str(exc.value) and tmp_path.name not in str(exc.value)


def test_missing_directory_unreadable(tmp_path):
    with pytest.raises(RewDistortionError) as exc:
        load_file_measurement(tmp_path / "nicht-vorhanden")
    assert _code(exc) == "FILE_UNREADABLE"


def test_root_that_is_a_file_is_not_regular(tmp_path):
    f = tmp_path / "datei.txt"
    f.write_bytes(b"x")
    with pytest.raises(RewDistortionError) as exc:
        load_file_measurement(f)
    assert _code(exc) == "FILE_NOT_REGULAR"


# --- UUID-Abgleich ------------------------------------------------------------------------------

def test_list_without_manifest_uuid_is_mismatch(tmp_path):
    other_list = json.dumps({"1": {"uuid": OTHER_UUID, "title": "x"}}).encode("utf-8")
    write_measurement(tmp_path, bodies={"measurement_list": other_list})
    with pytest.raises(RewDistortionError) as exc:
        load_file_curve(tmp_path)
    assert _code(exc) == "UUID_MISMATCH"


def test_summary_uuid_differs_is_mismatch(tmp_path):
    write_measurement(tmp_path, bodies={"summary": summary_bytes(uuid=OTHER_UUID)})
    with pytest.raises(RewDistortionError) as exc:
        load_file_curve(tmp_path)
    assert _code(exc) == "UUID_MISMATCH"


def test_manifest_request_path_is_layout_error(tmp_path):
    # Endpunktpfade sind fest; ein request_path im Manifest ist ein Strukturfehler.
    doc = manifest_for()
    doc["responses"]["version"]["request_path"] = "/version"
    write_measurement(tmp_path, manifest_doc=doc)
    with pytest.raises(RewDistortionError) as exc:
        load_file_measurement(tmp_path)
    assert _code(exc) == "INVALID_DATA_LAYOUT"


def test_fixed_paths_are_built_from_manifest_uuid(tmp_path):
    write_measurement(tmp_path)
    m = load_file_measurement(tmp_path)
    for role, path in PATHS.items():
        assert m.responses[role].request_path == path


def test_swapped_distortion_units_rejected_by_headers(tmp_path):
    write_measurement(tmp_path, bodies={
        "distortion_dbfs": distortion_bytes(ROWS_PCT, "percent"),
        "distortion_pct": distortion_bytes(ROWS_DBFS, "dBFS"),
    })
    with pytest.raises(RewDistortionError) as exc:
        load_file_curve(tmp_path)
    assert _code(exc) == "UNEXPECTED_HEADERS"


# --- Fehlerpriorität: Datei vor Parser vor UUID -----------------------------------------------

@pytest.mark.parametrize("bad", [
    'a<b.json', 'a>b.json', 'a"b.json', 'a|b.json', 'a*b.json', 'a?b.json',
    'a\x01b.json', 'a\x1fb.json', 'a\x7fb.json', 'a\ud800.json', 'a.json ', 'a.json.',
])
def test_forbidden_characters_and_trailing_space_or_dot_rejected(tmp_path, bad):
    doc = manifest_for()
    doc["responses"]["summary"]["file"] = bad
    write_measurement(tmp_path, manifest_doc=doc)
    with pytest.raises(RewDistortionError) as exc:
        load_file_measurement(tmp_path)
    assert _code(exc) == "FILE_PATH_REJECTED"


def test_directory_with_embedded_nul_is_file_unreadable(tmp_path):
    # os.lstat wirft ValueError bei eingebettetem NUL; das muss FILE_UNREADABLE ergeben.
    with pytest.raises(RewDistortionError) as exc:
        load_file_measurement(os.fspath(tmp_path) + "\x00x")
    assert _code(exc) == "FILE_UNREADABLE"


@pytest.mark.parametrize("role", ["version", "measurement_list"])
def test_assemble_rejects_wrong_fixed_path(tmp_path, role):
    write_measurement(tmp_path)
    responses = dict(load_file_measurement(tmp_path).responses)
    original = responses[role]
    responses[role] = RawResponse.from_bytes(
        "/falsch", None, TS, original.raw_bytes, source_kind="file"
    )
    with pytest.raises(RewDistortionError) as exc:
        assemble_measurement(responses, uuid=SYNTH_UUID)
    assert _code(exc) == "INVALID_DATA_LAYOUT"


@pytest.mark.parametrize("name", ["mess.v1.json", "über.json", ".hidden.json", "a.b.c.json"])
def test_valid_names_are_accepted(tmp_path, name):
    # Gültige Namen mit Punkten, Umlauten oder führendem Punkt dürfen nicht abgewiesen werden.
    write_measurement(tmp_path)
    doc = manifest_for()
    doc["responses"]["summary"]["file"] = name
    (tmp_path / name).write_bytes(summary_bytes())
    (tmp_path / "manifest.json").write_bytes(json.dumps(doc).encode("utf-8"))
    assert load_file_curve(tmp_path).ref.uuid == SYNTH_UUID


def test_parser_error_precedes_uuid_mismatch(tmp_path):
    write_measurement(tmp_path, bodies={
        "version": b"\xef\xbb\xbf" + VERSION,
        "measurement_list": json.dumps({"1": {"uuid": OTHER_UUID, "title": "x"}}).encode("utf-8"),
    })
    with pytest.raises(RewDistortionError) as exc:
        load_file_curve(tmp_path)
    assert _code(exc) == "INVALID_DATA_LAYOUT"


def test_file_error_precedes_parser_error(tmp_path):
    write_measurement(tmp_path, bodies={"version": b"\xef\xbb\xbf" + VERSION})
    with pytest.raises(RewDistortionError) as exc:
        load_file_curve(tmp_path, max_file_bytes=100)  # Summary zu groß, Version wäre fehlerhaft
    assert _code(exc) == "FILE_TOO_LARGE"


# --- Whitelist-Ausgabe --------------------------------------------------------------------------

def test_public_view_excludes_private_fields(tmp_path):
    write_measurement(tmp_path)
    view = public_view(load_file_curve(tmp_path))
    assert set(view) == {"uuid", "title", "rew_version", "date", "sample_rate",
                         "start_freq", "end_freq", "ppo", "points"}
    assert view["uuid"] == SYNTH_UUID and view["ppo"] == 3
    text = json.dumps(view, default=str)
    for private in ("SYNTH-CAL", "SYNTH-PRIVATE", "containingFilePath", "micCalPath",
                    "soundcardCalPath", "raw_bytes", "raw_sha256", tmp_path.name):
        assert private not in text
