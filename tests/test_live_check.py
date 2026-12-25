"""Stufe 3d: dBr-Gegenprobe und Messketten-Momentaufnahme, offline mit gefälschtem Opener."""

from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest
from rew_distortion import live_check as lc
from rew_distortion.exceptions import InvalidDataLayoutError, InvalidValueError, UnitMismatchError
from rew_distortion.parsers.distortion import parse_distortion
from rew_distortion.sources.rew_api import fetch_measurement

from synthetic import SYNTH_UUID, distortion_bytes
from test_rew_api import BASE, FakeOpener, make_table

U = SYNTH_UUID
# Passend zu ROWS_DBFS in test_rew_api: fund −6, H2 −41 (20 Hz) bzw. −42 (1 kHz), Noise −80 dBFS.
DBR_OK = [[20.0, 90.0, -35.0, -74.0, -35.0], [1000.0, 90.0, -36.0, -74.0, -36.0]]


def _curve():
    return fetch_measurement(U, opener=FakeOpener(make_table()))


def _dbr(rows):
    return parse_distortion(distortion_bytes(rows, "dBr"), "dBr")


def test_parser_accepts_dbr_row_without_thd_and_rejects_thd_without_harmonics():
    assert _dbr([[20.0, 27.3, 6.8]]).rows[0] == (20.0, 27.3, 6.8)
    with pytest.raises(InvalidDataLayoutError):
        _dbr([[20.0, 27.3, 0.0, 6.8]])
    with pytest.raises(InvalidDataLayoutError):  # dBFS bleibt bei mindestens 4 Werten
        parse_distortion(distortion_bytes([[20.0, -6.0, -80.0]], "dBFS"), "dBFS")


def test_crosscheck_consistent():
    r = lc.dbr_crosscheck(_curve(), _dbr(DBR_OK))
    assert r["points_compared"] == 2 and r["inconsistent_points"] == 0
    assert r["thd_dev_range_db"] == [0.0, 0.0]
    assert r["noise_dev_range_db"] == [0.0, 0.0]


def test_crosscheck_flags_thd_harmonic_and_noise():
    rows = [[20.0, 90.0, -34.0, -74.0, -35.0], [1000.0, 90.0, -36.0, -73.0, -35.0]]
    pts = lc.dbr_crosscheck(_curve(), _dbr(rows))["points"]
    assert pts[0]["flags"] == [lc.REW_THD_DBR_INCONSISTENT]
    assert set(pts[1]["flags"]) == {lc.REW_NOISE_DBR_INCONSISTENT, lc.REW_HARMONIC_DBR_INCONSISTENT}


def test_crosscheck_row_without_harmonics_is_not_compared():
    table = make_table(
        {
            "distortion_dbfs": (
                200,
                distortion_bytes(
                    [[20.0, -6.0, 0.0, -80.0], [1000.0, -6.0, -40.0, -80.0, -42.0]], "dBFS"
                ),
            ),
            "distortion_pct": (
                200,
                distortion_bytes(
                    [[20.0, -6.0, 0.0, 0.01], [1000.0, -6.0, 1.0, 0.01, 0.8]], "percent"
                ),
            ),
        }
    )
    curve = fetch_measurement(U, opener=FakeOpener(table))
    r = lc.dbr_crosscheck(curve, _dbr([[20.0, 90.0, -74.0], DBR_OK[1]]))
    assert r["points_compared"] == 1 and r["points"][0]["compared"] is False
    assert r["inconsistent_points"] == 0


@pytest.mark.parametrize("rows", [
    [[20.0, 90.0, -35.0, -74.0, -35.0]],  # Zeilenzahl
    [[20.0, 90.0, -35.0, -74.0, -35.0], [999.0, 90.0, -36.0, -74.0, -36.0]],  # Frequenz
    [[20.0, 90.0, -35.0, -74.0, -35.0, -50.0], DBR_OK[1]],  # Harmonischenzahl
])
def test_crosscheck_mismatch(rows):
    with pytest.raises(UnitMismatchError):
        lc.dbr_crosscheck(_curve(), _dbr(rows))


@pytest.mark.parametrize("tol", [0, -1, float("nan"), float("inf")])
def test_crosscheck_tolerance_range(tol):
    with pytest.raises(InvalidValueError):
        lc.dbr_crosscheck(_curve(), _dbr(DBR_OK), tolerance_db=tol)


def test_fetch_dbr_only_get_exact_url():
    url = BASE + lc.dbr_path(U)
    assert url.endswith("/distortion?unit=dBr&ppo=3")
    opener = FakeOpener({url: (200, distortion_bytes(DBR_OK, "dBr"))})
    assert len(lc.fetch_dbr(U, opener=opener).rows) == 2
    assert opener.requests == [("GET", url, 10.0)]


def test_fetch_dbr_rejects_bad_uuid_and_port():
    with pytest.raises(InvalidValueError):
        lc.fetch_dbr("x", opener=FakeOpener({}))
    with pytest.raises(InvalidValueError):
        lc.fetch_dbr(U, port=0, opener=FakeOpener({}))


def _settings_table(**over):
    neutral = {"compensations": {"2": {"polyCoefficients": [1.0], "polyPhases": [0.0]}}}
    docs = {
        "input_polynomial": neutral,
        "output_polynomial": {
            "compensations": {"48000": {"polyCoefficients": [1.0], "polyPhases": [0.0]}}
        },
        "full_scale_vrms": {"value": 1.0, "unit": "V"},
        "input_cal": {
            "currentInputSelection": "Geraetename",
            "separateCalFileForEachInput": False,
            "inputDeviceIsCWeighted": False,
            "calDataAllInputs": {"calFilePath": "C:\\Users\\x\\cal.txt", "dBFSAt94dBSPL": -22.9897,
                                 "fullScaleSineVrms": 1.0},
        },
    }
    docs.update(over)
    return {BASE + lc.SETTINGS_PATHS[k]: (200, json.dumps(v).encode()) for k, v in docs.items()}


def test_settings_whitelist_without_paths_or_device_names():
    opener = FakeOpener(_settings_table())
    s = lc.fetch_chain_settings(opener=opener)
    assert {m for m, _, _ in opener.requests} == {"GET"}
    text = json.dumps(s)
    assert "cal.txt" not in text and "Geraetename" not in text and "Users" not in text
    assert s["input_cal"]["cal_file_set"] is True
    assert s["generator_full_scale_vrms"] == 1.0
    assert s["flags"] == [lc.SETTINGS_AT_QUERY_TIME]


@pytest.mark.parametrize(
    "coeffs,phases", [([1.0, 0.01], [0.0, 0.0]), ([0.9], [0.0]), ([1.0], [5.0])]
)
def test_settings_polynomial_active(coeffs, phases):
    poly = {"compensations": {"2": {"polyCoefficients": coeffs, "polyPhases": phases}}}
    s = lc.fetch_chain_settings(opener=FakeOpener(_settings_table(input_polynomial=poly)))
    assert lc.POLYNOMIAL_ACTIVE in s["flags"]


def test_settings_polynomial_with_zero_higher_terms_is_neutral():
    poly = {
        "compensations": {"2": {"polyCoefficients": [1.0, 0.0, 0.0], "polyPhases": [0.0, 0.0, 0.0]}}
    }
    s = lc.fetch_chain_settings(opener=FakeOpener(_settings_table(input_polynomial=poly)))
    assert lc.POLYNOMIAL_ACTIVE not in s["flags"]


@pytest.mark.parametrize(
    "over",
    [
        {"full_scale_vrms": {"value": 1.0, "unit": "mV"}},
        {"full_scale_vrms": {"value": "1"}},
        {"input_polynomial": {"x": 1}},
        {
            "output_polynomial": {
                "compensations": {"1": {"polyCoefficients": ["a"], "polyPhases": []}}
            }
        },
        {"input_cal": []},
    ],
)
def test_settings_invalid_layout(over):
    with pytest.raises(InvalidDataLayoutError):
        lc.fetch_chain_settings(opener=FakeOpener(_settings_table(**over)))


def test_cli_argument_errors(tmp_path):
    assert lc.main(["--out", str(tmp_path)]) == 2
    assert lc.main(["--uuid", "x", "--out", str(tmp_path)]) == 2
    assert lc.main(["--settings", "--port", "0", "--out", str(tmp_path)]) == 2
    assert lc.main(["--uuid", U, "--tolerance-db", "0", "--out", str(tmp_path)]) == 2
    assert lc.main(["--settings", "--out", str(tmp_path / "fixtures" / "x")]) == 2


def test_cli_end_to_end(tmp_path, monkeypatch):
    table = {
        **make_table(),
        BASE + lc.dbr_path(U): (200, distortion_bytes(DBR_OK, "dBr")),
        **_settings_table(),
    }
    monkeypatch.setattr(lc, "_default_opener", lambda: FakeOpener(table))
    monkeypatch.setattr("rew_distortion.sources.rew_api._default_opener", lambda: FakeOpener(table))
    assert lc.main(["--uuid", U, "--settings", "--out", str(tmp_path)]) == 0
    report = json.loads((tmp_path / "live_check.json").read_text(encoding="utf-8"))
    assert report["measurements"][0]["inconsistent_points"] == 0
    assert report["settings"]["flags"] == [lc.SETTINGS_AT_QUERY_TIME]
    assert report["settings"]["linked_uuids"] == [U]
    started = datetime.fromisoformat(report["query_started_utc"])
    finished = datetime.fromisoformat(report["query_finished_utc"])
    assert started.utcoffset() == timedelta(0) and started <= finished


def test_cli_api_unavailable(tmp_path, monkeypatch, capsys):
    table = {url: OSError("weg") for url in _settings_table()}
    monkeypatch.setattr(lc, "_default_opener", lambda: FakeOpener(table))
    assert lc.main(["--settings", "--out", str(tmp_path)]) == 1
    assert "API_UNAVAILABLE" in capsys.readouterr().err


# --- Review-Nachbesserungen PR #9 ---------------------------------------------------------


@pytest.mark.parametrize(
    "over",
    [
        {"input_polynomial": {"compensations": {}}},
        {
            "input_polynomial": {
                "compensations": {"Mikrofon C:/x": {"polyCoefficients": [1.0], "polyPhases": [0.0]}}
            }
        },
        {"input_polynomial": {"compensations": {"2": {"polyCoefficients": [], "polyPhases": []}}}},
        {
            "input_polynomial": {
                "compensations": {"2": {"polyCoefficients": [1.0, 0.0], "polyPhases": [0.0]}}
            }
        },
        {
            "input_polynomial": {
                "compensations": {"2": {"polyCoefficients": [True], "polyPhases": [0.0]}}
            }
        },
        {"full_scale_vrms": {"value": 0, "unit": "V"}},
        {"full_scale_vrms": {"value": -5.0, "unit": "V"}},
    ],
)
def test_settings_fail_closed_after_review(over):
    with pytest.raises(InvalidDataLayoutError):
        lc.fetch_chain_settings(opener=FakeOpener(_settings_table(**over)))


@pytest.mark.parametrize("value", ["C:/x", {"p": "C:/x"}, ["C:/x"], 1])
def test_settings_non_bool_flags_are_not_echoed(value):
    cal = {
        "separateCalFileForEachInput": False,
        "inputDeviceIsCWeighted": value,
        "calDataAllInputs": {"calFilePath": "", "dBFSAt94dBSPL": -20.0, "fullScaleSineVrms": 1.0},
    }
    s = lc.fetch_chain_settings(opener=FakeOpener(_settings_table(input_cal=cal)))
    assert s["input_cal"]["input_c_weighted"] is None
    assert "C:/x" not in json.dumps(s)


@pytest.mark.parametrize("separate", [True, None, "C:/x"])
def test_settings_per_input_cal_not_evaluated(separate):
    cal = {
        "separateCalFileForEachInput": separate,
        "calDataAllInputs": {
            "calFilePath": "C:/x",
            "dBFSAt94dBSPL": -20.0,
            "fullScaleSineVrms": 1.0,
        },
    }
    view = lc.fetch_chain_settings(opener=FakeOpener(_settings_table(input_cal=cal)))["input_cal"]
    assert view["cal_not_evaluated"] is True
    assert "dbfs_at_94db_spl" not in view and "cal_file_set" not in view
    assert "C:/x" not in json.dumps(view)


@pytest.mark.parametrize("h", [7500.0, -3200.0])
def test_own_thd_extreme_values_stay_finite(h):
    import math
    v = lc._own_relative_thd_db({2: h, 3: h - 10.0}, 0.0)
    assert math.isfinite(v) and abs(v - (h + 10 * math.log10(1.1))) < 1e-9


def test_crosscheck_maps_columns_by_harmonic_number():
    table = make_table(
        {
            "distortion_dbfs": (
                200,
                distortion_bytes(
                    [
                        [20.0, -6.0, -40.0, -80.0, -41.0, -51.0],
                        [1000.0, -6.0, -40.0, -80.0, -42.0, -52.0],
                    ],
                    "dBFS",
                ),
            ),
            "distortion_pct": (
                200,
                distortion_bytes(
                    [[20.0, -6.0, 1.0, 0.01, 0.9, 0.3], [1000.0, -6.0, 1.0, 0.01, 0.8, 0.2]],
                    "percent",
                ),
            ),
        }
    )
    curve = fetch_measurement(U, opener=FakeOpener(table))
    rows = [
        [20.0, 90.0, -34.586, -74.0, -35.0, -45.0],
        [1000.0, 90.0, -35.586, -74.0, -45.0, -36.0],
    ]
    pts = lc.dbr_crosscheck(curve, _dbr(rows))["points"]
    assert pts[0]["flags"] == []  # H2 −35, H3 −45 an der richtigen Spalte
    assert lc.REW_HARMONIC_DBR_INCONSISTENT in pts[1]["flags"]  # H2/H3 vertauscht


def test_cli_settings_only_has_empty_link(tmp_path, monkeypatch):
    monkeypatch.setattr(lc, "_default_opener", lambda: FakeOpener(_settings_table()))
    assert lc.main(["--settings", "--out", str(tmp_path)]) == 0
    report = json.loads((tmp_path / "live_check.json").read_text(encoding="utf-8"))
    assert report["settings"]["linked_uuids"] == []
    assert "query_started_utc" in report and "query_finished_utc" in report


def test_cli_unwritable_output_reports_without_path(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(lc, "_default_opener", lambda: FakeOpener(_settings_table()))
    target = tmp_path / "belegt"
    target.write_text("Datei statt Ordner", encoding="utf-8")
    assert lc.main(["--settings", "--out", str(target)]) == 1
    err = capsys.readouterr().err
    assert "Ausgabe nicht schreibbar" in err and "belegt" not in err
