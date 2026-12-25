"""Stufe 3a: Referenzvergleich, Bandstatistik und Kommandozeile (offline, synthetische Daten)."""

from __future__ import annotations

import json

import pytest
from rew_distortion.band_stats import _summary, band_of, band_statistics
from rew_distortion.compare import compare_curves, main
from rew_distortion.multi import analyze_for_comparison, build_report, to_markdown
from rew_distortion.sources.file_loader import load_file_curve

from synthetic import distortion_bytes, summary_bytes

UA = "00000000-0000-4000-8000-000000000011"
UB = "00000000-0000-4000-8000-000000000012"
UC = "00000000-0000-4000-8000-000000000013"
VERSION = b'{"message": "5.40 Beta 135 API 0.9.8"}'
# H2 und H3 vorhanden, damit ein Harmonischenprofil entsteht (ohne Profil gibt es keine ΔTHD).
# dBFS- und Prozentzeilen haben dieselbe Länge (§4 Regel 4).
ROWS_PCT = [
    [20.0, -6.0, 1.0, 0.01, 0.9, 0.3],
    [200.0, -6.0, 1.0, 0.01, 0.9, 0.3],
    [1000.0, -6.0, 1.0, 0.01, 0.8, 0.3],
]
ROWS_A = [
    [20.0, -6.0, -40.0, -80.0, -41.0, -50.0],
    [200.0, -6.0, -40.0, -80.0, -41.0, -50.0],
    [1000.0, -6.0, -40.0, -80.0, -42.0, -50.0],
]
ROWS_B = [
    [20.0, -6.0, -40.0, -80.0, -41.0, -50.0],
    [200.0, -6.0, -40.0, -80.0, -37.0, -50.0],
    [1000.0, -6.0, -40.0, -80.0, -42.0, -50.0],
]


def _dir(root, uuid: str, rows_dbfs, rows_pct=ROWS_PCT) -> str:
    root.mkdir(parents=True, exist_ok=True)
    files = {
        "version": "version.json",
        "measurement_list": "list.json",
        "summary": "summary.json",
        "distortion_dbfs": "dbfs.json",
        "distortion_pct": "pct.json",
    }
    bodies = {
        "version": VERSION,
        "measurement_list": json.dumps({"1": {"uuid": uuid, "title": "synthetisch"}}).encode(
            "utf-8"
        ),
        "summary": summary_bytes(uuid=uuid),
        "distortion_dbfs": distortion_bytes(rows_dbfs, "dBFS"),
        "distortion_pct": distortion_bytes(rows_pct, "percent"),
    }
    for role, name in files.items():
        (root / name).write_bytes(bodies[role])
    manifest = {"uuid": uuid, "responses": {role: {"file": name} for role, name in files.items()}}
    (root / "manifest.json").write_bytes(json.dumps(manifest).encode("utf-8"))
    return str(root)


@pytest.fixture
def curves(tmp_path):
    # Wie in der CLI: Dateikurven werden analysiert, bevor verglichen wird.
    a = analyze_for_comparison(load_file_curve(_dir(tmp_path / "a", UA, ROWS_A)))
    b = analyze_for_comparison(load_file_curve(_dir(tmp_path / "b", UB, ROWS_B)))
    c = analyze_for_comparison(load_file_curve(_dir(tmp_path / "c", UC, ROWS_A)))
    return a, b, c


def test_reference_comparison_matches_pairwise_compare_curves(curves):
    a, b, c = curves
    report = build_report(a, [b, c])
    assert [x["second_uuid"] for x in report["comparisons"]] == [UB, UC]
    assert report["comparisons"][0]["n_common_freqs"] == len(compare_curves(a, b).common_freqs)
    assert report["comparisons"][1]["n_common_freqs"] == len(compare_curves(a, c).common_freqs)


def test_self_comparison_gives_zero_differences(curves):
    a, _, _ = curves
    bands = build_report(a, [a])["comparisons"][0]["bands"]
    for band in bands:
        for key in ("delta_thd_pp", "delta_hn_db"):
            if band[key]["n"]:
                assert band[key]["max_abs"] == 0.0 and band[key]["median_abs"] == 0.0
    assert sum(b["delta_hn_db"]["n"] for b in bands) > 0


def test_harmonic_difference_lands_in_expected_band(curves):
    a, b, _ = curves
    bands = {x["band"]: x for x in build_report(a, [b])["comparisons"][0]["bands"]}
    hn = bands["100-500 Hz"]["delta_hn_db"]  # H2 und H3 bei 200 Hz: zwei Werte
    assert hn["n"] == 2
    assert hn["max_abs"] == 4.0
    assert hn["freq_at_max_hz"] == 200.0
    # 20 Hz hat in beiden Messungen dieselben Werte: gezählt, mit Differenz 0.
    assert bands["20-100 Hz"]["delta_hn_db"]["n"] == 2
    assert bands["20-100 Hz"]["delta_hn_db"]["max_abs"] == 0.0
    # ΔTHD kommt aus den dBFS-Werten (§5): der geänderte H2 bei 200 Hz ergibt eine ΔTHD ungleich 0.
    thd = bands["100-500 Hz"]["delta_thd_pp"]
    assert thd["n"] == 1 and thd["max_abs"] > 0.0 and thd["freq_at_max_hz"] == 200.0


def test_tie_at_maximum_uses_lowest_frequency():
    assert _summary([(2.0, 150.0), (2.0, 300.0)])["freq_at_max_hz"] == 150.0


def test_empty_band_is_none_not_zero():
    assert _summary([]) == {"n": 0, "median_abs": None, "max_abs": None, "freq_at_max_hz": None}


@pytest.mark.parametrize(("freq", "expected"), [
    (19.9, None), (20.0, "20-100 Hz"), (99.9, "20-100 Hz"), (100.0, "100-500 Hz"),
    (500.0, "500-2000 Hz"), (2000.0, "500-2000 Hz"), (2000.1, None),
])
def test_band_boundaries(freq, expected):
    assert band_of(freq) == expected


def test_band_statistics_without_points_is_empty_not_zero(curves):
    a, b, _ = curves
    comparison = compare_curves(a, b)
    stats = band_statistics(comparison)
    assert all(set(s) == {"band", "delta_thd_pp", "delta_hn_db"} for s in stats)


def test_markdown_has_no_titles_or_paths(curves, tmp_path):
    a, b, _ = curves
    md = to_markdown(build_report(a, [b]))
    assert "synthetisch" not in md
    assert str(tmp_path) not in md


def test_cli_writes_deterministic_outputs_without_paths(tmp_path):
    ref = _dir(tmp_path / "ref", UA, ROWS_A)
    other = _dir(tmp_path / "oth", UB, ROWS_B)
    out1, out2 = tmp_path / "out1", tmp_path / "out2"
    assert main(["--reference", ref, "--out", str(out1), other]) == 0
    assert main(["--reference", ref, "--out", str(out2), other]) == 0
    for name in ("vergleich.json", "vergleich.md"):
        assert (out1 / name).read_bytes() == (out2 / name).read_bytes()
    text = (out1 / "vergleich.json").read_text(encoding="utf-8")
    assert str(tmp_path) not in text and "synthetisch" not in text
    # Regression: die CLI analysiert die Kurven, sonst fehlt das Profil und damit ΔTHD.
    band = {b["band"]: b for b in json.loads(text)["comparisons"][0]["bands"]}
    assert band["100-500 Hz"]["delta_thd_pp"]["n"] == 1


def test_cli_refuses_output_under_fixtures(tmp_path):
    ref = _dir(tmp_path / "ref", UA, ROWS_A)
    other = _dir(tmp_path / "oth", UB, ROWS_B)
    out = tmp_path / "tests" / "fixtures" / "x"
    assert main(["--reference", ref, "--out", str(out), other]) == 2
    assert not out.exists()


def test_cli_reports_code_without_path(tmp_path, capsys):
    other = _dir(tmp_path / "oth", UB, ROWS_B)
    missing = tmp_path / "nicht-da"
    assert main(["--reference", str(missing), "--out", str(tmp_path / "o"), other]) == 1
    err = capsys.readouterr().err
    assert "FILE_UNREADABLE" in err
    assert str(tmp_path) not in err


# --- Abnahme §12: Mismatch-Flags im Mehrkurven-Bericht und Ausschluss von HTTP-Schreibzugriffen ---

def test_report_flags_grid_mismatch(curves):
    from dataclasses import replace
    a, b, _ = curves
    coarser = replace(b, points=b.points[:2])  # anderes Frequenzraster
    flags = build_report(a, [coarser])["comparisons"][0]["flags"]
    assert "GRID_MISMATCH" in flags
    # Gegenprobe: gleiches Raster ohne Eingriff hat kein GRID_MISMATCH.
    assert "GRID_MISMATCH" not in build_report(a, [b])["comparisons"][0]["flags"]


def test_report_flags_harmonic_set_mismatch(curves):
    from dataclasses import replace

    a, b, _ = curves
    changed = []
    for p in b.points:
        if p.freq_hz == 200.0:
            k = max(
                p.harmonics_dbfs
            # höchste Harmonische fehlt bei 200 Hz; die Menge bleibt lückenlos ab 2 (sonst
            # INVALID_DATA_LAYOUT)
            )
            hs = {n: v for n, v in p.harmonics_dbfs.items() if n != k}
            hp = {n: v for n, v in p.rew_harmonics_pct.items() if n != k}
            p = replace(p, harmonics_dbfs=hs, rew_harmonics_pct=hp)
        changed.append(p)
    other = replace(b, points=tuple(changed))
    flags = build_report(a, [other])["comparisons"][0]["flags"]
    assert "HARMONIC_SET_MISMATCH" in flags
    # Gegenprobe: unveränderte Harmonikmengen ergeben kein HARMONIC_SET_MISMATCH.
    assert "HARMONIC_SET_MISMATCH" not in build_report(a, [b])["comparisons"][0]["flags"]


def test_cli_makes_no_http_request(tmp_path, monkeypatch):
    import http.client
    import socket

    def _forbidden(*_args, **_kwargs):
        raise AssertionError("Netzwerkzugriff im Dateipfad")

    monkeypatch.setattr(http.client.HTTPConnection, "request", _forbidden)
    monkeypatch.setattr(socket.socket, "connect", _forbidden)
    ref = _dir(tmp_path / "ref", UA, ROWS_A)
    other = _dir(tmp_path / "oth", UB, ROWS_B)
    assert main(["--reference", ref, "--out", str(tmp_path / "o"), other]) == 0


@pytest.mark.parametrize("module", [
    "band_stats.py", "multi.py", "compare.py", "analysis.py", "sources/file_loader.py",
])
def test_stage_3a_source_has_no_write_methods_or_http(module):
    import pathlib
    import rew_distortion
    src = (pathlib.Path(rew_distortion.__file__).parent / module).read_text(encoding="utf-8")
    for forbidden in ('"POST"', "'POST'", '"PUT"', "'PUT'", '"DELETE"', "'DELETE'",
                      "http.client", "urllib", "requests"):
        assert forbidden not in src, f"{module} enthält {forbidden}"


# --- Stufe 3b: UUID-Modus über den GET-Adapter (nur Mock-Opener, kein Live-Zugriff) ---

from rew_distortion.sources import rew_api  # noqa: E402
from rew_distortion.sources.file_loader import _endpoint_paths  # noqa: E402
from rew_distortion.sources.rew_api import DEFAULT_PORT  # noqa: E402
from test_rew_api import FakeOpener  # noqa: E402

API_BASE = f"http://127.0.0.1:{DEFAULT_PORT}"


def _patch_api(monkeypatch, *pairs):
    """pairs: (uuid, rows_dbfs) je Messung. Ersetzt den Standard-Opener durch einen Fake mit
    allen Antworten.
    """
    table = {}
    entries = {}
    for uuid, rows in pairs:
        entries[str(len(entries) + 1)] = {"uuid": uuid, "title": "synthetisch"}
        bodies = {
            "summary": summary_bytes(uuid=uuid),
            "distortion_dbfs": distortion_bytes(rows, "dBFS"),
            "distortion_pct": distortion_bytes(ROWS_PCT, "percent"),
        }
        for role, path in _endpoint_paths(uuid).items():
            if role in bodies:
                table[API_BASE + path] = (200, bodies[role])
    listing = json.dumps(entries).encode("utf-8")
    for uuid, _ in pairs:
        table[API_BASE + _endpoint_paths(uuid)["version"]] = (200, VERSION)
        table[API_BASE + _endpoint_paths(uuid)["measurement_list"]] = (200, listing)
    opener = FakeOpener(table)
    monkeypatch.setattr(rew_api, "_default_opener", lambda: opener)
    return opener


def test_uuid_mode_bands_equal_file_mode(tmp_path, monkeypatch):
    _patch_api(monkeypatch, (UA, ROWS_A), (UB, ROWS_B))
    api_out, file_out = tmp_path / "api", tmp_path / "file"
    assert main(["--reference-uuid", UA, "--uuid", UB, "--out", str(api_out)]) == 0
    ref = _dir(tmp_path / "ref", UA, ROWS_A)
    oth = _dir(tmp_path / "oth", UB, ROWS_B)
    assert main(["--reference", ref, "--out", str(file_out), oth]) == 0
    api = json.loads((api_out / "vergleich.json").read_text(encoding="utf-8"))
    fil = json.loads((file_out / "vergleich.json").read_text(encoding="utf-8"))
    assert [c["bands"] for c in api["comparisons"]] == [c["bands"] for c in fil["comparisons"]]
    assert api["reference_uuid"] == UA


def test_uuid_mode_uses_only_get_on_localhost(tmp_path, monkeypatch):
    opener = _patch_api(monkeypatch, (UA, ROWS_A), (UB, ROWS_B))
    assert main(["--reference-uuid", UA, "--uuid", UB, "--out", str(tmp_path / "o")]) == 0
    assert opener.requests and all(m == "GET" for m, _, _ in opener.requests)
    assert all(u.startswith("http://127.0.0.1:") for _, u, _ in opener.requests)


def test_uuid_mode_refuses_mixing_without_paths(tmp_path, capsys):
    rc = main(
        [
            "--reference-uuid",
            UA,
            "--uuid",
            UB,
            "--reference",
            str(tmp_path),
            "--out",
            str(tmp_path / "o"),
        ]
    )
    assert rc == 2
    err = capsys.readouterr().err
    assert "MODE_MIXED" in err and str(tmp_path) not in err
    assert not (tmp_path / "o").exists()


def test_uuid_mode_needs_reference_and_uuid(tmp_path, capsys):
    assert main(["--reference-uuid", UA, "--out", str(tmp_path / "o")]) == 2
    assert "MODE_INCOMPLETE" in capsys.readouterr().err


def test_file_mode_needs_dirs(tmp_path, capsys):
    ref = _dir(tmp_path / "ref", UA, ROWS_A)
    assert main(["--reference", ref, "--out", str(tmp_path / "o")]) == 2
    assert "MODE_INCOMPLETE" in capsys.readouterr().err


def test_uuid_mode_fetch_failure_aborts_without_output(tmp_path, monkeypatch, capsys):
    opener = _patch_api(monkeypatch, (UA, ROWS_A), (UB, ROWS_B))
    opener.table[API_BASE + _endpoint_paths(UB)["distortion_dbfs"]] = OSError()
    out = tmp_path / "o"
    assert main(["--reference-uuid", UA, "--uuid", UB, "--out", str(out)]) == 1
    err = capsys.readouterr().err
    assert "API_UNAVAILABLE" in err
    assert "127.0.0.1" not in err and str(tmp_path) not in err
    assert not out.exists()


def test_uuid_mode_rejects_invalid_port_before_any_request(tmp_path, monkeypatch, capsys):
    opener = _patch_api(monkeypatch, (UA, ROWS_A), (UB, ROWS_B))
    out = tmp_path / "o"
    rc = main(["--reference-uuid", UA, "--uuid", UB, "--port", "0", "--out", str(out)])
    assert rc == 2
    assert "PORT_RANGE" in capsys.readouterr().err
    assert opener.requests == [] and not out.exists()


def test_uuid_mode_rejects_invalid_uuid_before_any_request(tmp_path, monkeypatch, capsys):
    opener = _patch_api(monkeypatch, (UA, ROWS_A), (UB, ROWS_B))
    out = tmp_path / "o"
    rc = main(["--reference-uuid", "keine-uuid", "--uuid", UB, "--out", str(out)])
    assert rc == 2
    assert "UUID_FORMAT" in capsys.readouterr().err
    assert opener.requests == [] and not out.exists()


def test_file_mode_rejects_port(tmp_path, capsys):
    ref = _dir(tmp_path / "ref", UA, ROWS_A)
    other = _dir(tmp_path / "oth", UB, ROWS_B)
    assert main(["--reference", ref, "--port", "4735", "--out", str(tmp_path / "o"), other]) == 2
    assert "MODE_MIXED" in capsys.readouterr().err


@pytest.mark.parametrize("argv_extra", [
    ["--reference", "DIR"],          # UUID-Modus mit Verzeichnis-Referenz
    ["DIR"],                         # UUID-Modus mit weiterem Verzeichnis
    ["--reference", "DIR", "DIR"],   # gemischt, beide Zweige
])
def test_uuid_mode_refuses_each_mixed_combination(tmp_path, monkeypatch, capsys, argv_extra):
    opener = _patch_api(monkeypatch, (UA, ROWS_A), (UB, ROWS_B))
    extra = [str(tmp_path) if x == "DIR" else x for x in argv_extra]
    out = tmp_path / "o"
    rc = main(["--reference-uuid", UA, "--uuid", UB, *extra, "--out", str(out)])
    assert rc == 2
    err = capsys.readouterr().err
    assert "MODE_MIXED" in err and str(tmp_path) not in err
    assert opener.requests == [] and not out.exists()


def test_incomplete_modes_make_no_request_and_no_output(tmp_path, monkeypatch, capsys):
    opener = _patch_api(monkeypatch, (UA, ROWS_A), (UB, ROWS_B))
    out = tmp_path / "o"
    assert main(["--reference-uuid", UA, "--out", str(out)]) == 2
    assert main(["--uuid", UB, "--out", str(out)]) == 2
    assert main(["--out", str(out)]) == 2
    err = capsys.readouterr().err
    assert err.count("MODE_INCOMPLETE") == 3
    assert opener.requests == [] and not out.exists()


def test_uuid_mode_output_has_no_title_and_refuses_fixtures(tmp_path, monkeypatch):
    _patch_api(monkeypatch, (UA, ROWS_A), (UB, ROWS_B))
    out = tmp_path / "o"
    assert main(["--reference-uuid", UA, "--uuid", UB, "--out", str(out)]) == 0
    text = (out / "vergleich.json").read_text(encoding="utf-8") + (out / "vergleich.md").read_text(
        encoding="utf-8"
    )
    assert "synthetisch" not in text and str(tmp_path) not in text
    fixtures_out = tmp_path / "tests" / "fixtures" / "x"
    assert main(["--reference-uuid", UA, "--uuid", UB, "--out", str(fixtures_out)]) == 2
    assert not fixtures_out.exists()


# --- Stufe 3c (§12.2): Frequenzen mit PROFILE_INCOMPLETE ---

def _without_h3_at(curve, freq):
    from dataclasses import replace
    changed = []
    for p in curve.points:
        if p.freq_hz == freq:
            k = max(p.harmonics_dbfs)  # H3 ist bei den Testdaten die höchste Harmonische
            hs = {n: v for n, v in p.harmonics_dbfs.items() if n != k}
            hp = {n: v for n, v in p.rew_harmonics_pct.items() if n != k}
            p = replace(p, harmonics_dbfs=hs, rew_harmonics_pct=hp)
        changed.append(p)
    # Neu analysieren, damit das Profil der Punkte zur geänderten Harmonikmenge passt.
    return analyze_for_comparison(replace(curve, points=tuple(changed)))


def test_profile_incomplete_freqs_lists_point_without_h3(curves):
    from rew_distortion.multi import profile_incomplete_freqs
    a, b, _ = curves
    other = _without_h3_at(b, 200.0)
    comparison = compare_curves(a, other)
    assert profile_incomplete_freqs(comparison) == [200.0]
    assert build_report(a, [other])["comparisons"][0]["profile_incomplete_freqs_hz"] == [200.0]


def test_profile_incomplete_freqs_empty_for_identical_harmonics(curves):
    from rew_distortion.multi import profile_incomplete_freqs
    a, b, _ = curves
    assert profile_incomplete_freqs(compare_curves(a, b)) == []
    assert build_report(a, [b])["comparisons"][0]["profile_incomplete_freqs_hz"] == []


def test_markdown_shows_profile_incomplete_line(curves):
    a, b, _ = curves
    md_hit = to_markdown(build_report(a, [_without_h3_at(b, 200.0)]))
    md_none = to_markdown(build_report(a, [b]))
    assert "PROFILE_INCOMPLETE bei Frequenzen (Hz): 200" in md_hit
    assert "PROFILE_INCOMPLETE bei Frequenzen (Hz): keine" in md_none


def test_report_shows_measurement_hints_and_noise_share(tmp_path):
    noisy = [[*r[:3], -20.0, *r[4:]] for r in ROWS_B]
    noisy_pct = [[*r[:3], 20.0, *r[4:]] for r in ROWS_PCT]
    a = _dir(tmp_path / "a", UA, ROWS_A)
    b = _dir(tmp_path / "b", UB, noisy, noisy_pct)
    out = tmp_path / "out"
    assert main(["--reference", a, "--out", str(out), b]) == 0

    report = json.loads((out / "vergleich.json").read_text(encoding="utf-8"))
    expected = ["CALIBRATION_UNCONFIRMED", "DUPLICATE_TITLE"]
    assert report["reference_measurement_flags"] == expected
    assert report["comparisons"][0]["second_measurement_flags"] == expected

    text = (out / "vergleich.md").read_text(encoding="utf-8")
    hints = "CALIBRATION_UNCONFIRMED, DUPLICATE_TITLE"
    assert f"Hinweise zur Referenzmessung: {hints}\n" in text
    assert f"- Hinweise zu dieser Messung: {hints}\n" in text
    assert "- Hinweise zum Vergleich: keine\n" in text
    assert (
        "- NOISE_LIMITED: 3 von 3 (100.0 %), Schwelle Referenz 20 dB, Vergleich 20 dB\n" in text
    )
    assert "synthetisch" not in text  # Titel erscheinen weiterhin nicht


def test_markdown_noise_share_without_common_frequency(tmp_path):
    a = analyze_for_comparison(load_file_curve(_dir(tmp_path / "a", UA, ROWS_A[:1], ROWS_PCT[:1])))
    b = analyze_for_comparison(load_file_curve(_dir(tmp_path / "b", UB, ROWS_B[1:], ROWS_PCT[1:])))
    text = to_markdown(build_report(a, [b]))
    assert "- NOISE_LIMITED: 0 von 0, Schwelle" in text
