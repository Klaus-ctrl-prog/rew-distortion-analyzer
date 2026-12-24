"""Integrationstests gegen die 19 Git-Fixtures (Spezifikation 1.3, §8.1 bis §8.3).

Die Tests lesen nur. Sie verändern keine Datei unter tests/fixtures/.

Grenzen (wichtig für die Aussagekraft):
  - Die Fixtures enthalten keine Summary-Dateien; diese sind lokal. Deshalb gibt es keine
    Zuordnung Fixture → Titel. Regressionswerte je Fixture werden als sortierte Listen verglichen.
  - Kalibrierwerte je Messung (spl_offset_db) sind nicht in Git. Der Pipeline-Test verwendet für
    Summary-Felder, die nicht in Git liegen, ausdrücklich gekennzeichnete Platzhalter. Er prüft die
    Verarbeitung, nicht die Richtigkeit dieser Metadaten.
  - Der SPL-Test prüft die Konsistenz des Offsets innerhalb einer Messung und die Zuordnung zu einem
    der beiden in §8.2 genannten Werte. Er ist kein Provenienznachweis des Offsets.
"""

import hashlib
import json
import re
from pathlib import Path

import pytest
from rew_distortion.analysis import analyze_curve
from rew_distortion.compare import compare_curves
from rew_distortion.models import MeasurementRef, SourceInfo, UserInput
from rew_distortion.parsers.distortion import combine_units, parse_distortion
from rew_distortion.parsers.version import parse_version
from rew_distortion.provenance import RawResponse
from rew_distortion.quality.rules import GRID_MISMATCH, NOISE_LIMITED
from rew_distortion.report import comparison_report, curve_report
from rew_distortion.validation.consistency import (
    REW_THD_DBFS_INCONSISTENT,
    _SQRT2_DB,
    check_harmonic,
    check_noise,
    check_thd,
    fund_spl,
)
from rew_distortion.validation.tolerance import on_quantum_grid

GIT = Path(__file__).parent / "fixtures" / "capture_20261127T112555906373Z" / "git_candidates"
NAME = re.compile(r"^(\d\d)_([0-9a-f-]{36})_distortion_(dBFS|percent)\.body$")

EXPECTED_ROWS = 270
EXPECTED_ROWS_WITH_HARMONICS = 251
EXPECTED_HN_VALUES = 1715
EXPECTED_NOISE_VALUES = 270

# §8.3, je Fixture, sortiert (Zuordnung zu Titeln ohne lokale Summaries nicht möglich)
EXPECTED_THD = sorted(
    [0.888428, 0.953735, 0.917225, 0.761020, 0.892416, 0.939187, 0.917631, 0.879119, 0.958091]
)
EXPECTED_HN = sorted(
    [0.982240, 0.990815, 0.965831, 0.994840, 0.988072, 0.950377, 0.977866, 0.959021, 0.982332]
)
EXPECTED_NOISE = sorted(
    [0.942330, 0.776234, 0.927175, 0.992611, 0.923973, 0.906426, 0.923506, 0.832241, 0.947104]
)
SPL_OFFSET_CANDIDATES = (126.627, 125.627)
SPL_TOL = 0.0015
TS = "2026-11-27T11:25:56.032+00:00"


def _read_measurements():
    """Liest alle Distortion-Bodies und liefert je Messung die Rohdaten mit Meta-Angaben."""
    by_uuid: dict[str, dict] = {}
    for path in sorted(GIT.glob("*_distortion_*.body")):
        m = NAME.match(path.name)
        assert m, f"unerwarteter Dateiname: {path.name}"
        meta = json.loads(path.with_suffix(".meta.json").read_text(encoding="utf-8"))
        entry = by_uuid.setdefault(m.group(2), {})
        entry[m.group(3)] = (path.read_bytes(), meta["request_path"])
    return by_uuid


@pytest.fixture(scope="module")
def measurements():
    """Je Messung: (uuid, dBFS-Tabelle, Prozent-Tabelle, Rohpunkte)."""
    out = []
    for uuid, parts in sorted(_read_measurements().items()):
        dbfs = parse_distortion(parts["dBFS"][0], "dBFS")
        pct = parse_distortion(parts["percent"][0], "percent")
        out.append((uuid, dbfs, pct, combine_units(dbfs, pct)))
    return out


@pytest.fixture(scope="module")
def analyzed(measurements):
    """Kurven über den gesamten Weg Rohbytes → Analyse. Platzhalter nur für Felder, die nicht in
    Git liegen.
    """
    version_msg = parse_version((GIT / "00_version.body").read_bytes())
    raw_version = RawResponse.from_bytes(
        "/version", 200, TS, (GIT / "00_version.body").read_bytes()
    )
    raw_list = RawResponse.from_bytes("/measurements", 200, TS, b"{}", placeholder=True)
    curves = []
    for uuid, _, _, points in measurements:
        parts = _read_measurements()[uuid]
        raw_dbfs = RawResponse.from_bytes(parts["dBFS"][1], 200, TS, parts["dBFS"][0])
        raw_pct = RawResponse.from_bytes(parts["percent"][1], 200, TS, parts["percent"][0])
        raw_summary = RawResponse.from_bytes(
            f"/measurements/{uuid}", 200, TS, b'{"placeholder": true}', placeholder=True
        )
        ppo = int(re.search(r"ppo=(\d+)", parts["dBFS"][1]).group(1))
        src = SourceInfo(
            raw_version=raw_version,
            raw_measurement_list=raw_list,
            raw_summary=raw_summary,
            raw_distortion_dbfs=raw_dbfs,
            raw_distortion_pct=raw_pct,
            api_version=version_msg,
            rew_version="unbekannt (Summary nicht in Git)",
            sample_rate=1.0,
            start_freq=1.0,
            end_freq=1.0,  # Platzhalter, siehe placeholder_fields
            date="unbekannt (Summary nicht in Git)",
            ppo=ppo,
            mic_cal_path=None,
            spl_offset_db=None,
            placeholder_fields=(
                "rew_version",
                "date",
                "sample_rate",
                "start_freq",
                "end_freq",
                "mic_cal_path",
                "spl_offset_db",
            ),
        )
        curves.append(
            analyze_curve(
                MeasurementRef(uuid, uuid),
                src,
                points,
                UserInput(spl_calibration_confirmed=False),
                noise_threshold_db=20.0,
            )
        )
    return tuple(curves)


def test_git_candidate_count_is_19():
    assert len(list(GIT.glob("*.body"))) == 19


def test_each_body_matches_its_meta_hash_and_length():
    for body in sorted(GIT.glob("*.body")):
        meta = json.loads(
            body.with_suffix("").with_suffix(".meta.json").read_text(encoding="utf-8")
        )
        data = body.read_bytes()
        assert hashlib.sha256(data).hexdigest() == meta["raw_sha256"], body.name
        assert len(data) == meta["byte_length"], body.name
        assert meta["http_status"] == 200, body.name


def test_version_fixture_parses():
    assert parse_version((GIT / "00_version.body").read_bytes()) == "5.40 Beta 135 API 0.9.8"


def test_nine_measurements_with_both_units(measurements):
    assert len(measurements) == 9


def test_row_and_value_counts(measurements):
    rows = [p for _, _, _, pts in measurements for p in pts]
    assert len(rows) == EXPECTED_ROWS
    assert sum(1 for p in rows if p.has_harmonics) == EXPECTED_ROWS_WITH_HARMONICS
    assert sum(len(p.harmonics_dbfs) for p in rows) == EXPECTED_HN_VALUES
    assert sum(1 for p in rows if p.rew_noise_pct is not None) == EXPECTED_NOISE_VALUES


def test_thd_within_tolerance_and_regression(measurements):
    per_fixture = []
    for _, _, _, pts in measurements:
        worst = 0.0
        for p in pts:
            c = check_thd(p)
            if c is None:
                continue
            assert c.ok, f"THD außerhalb B bei {p.freq_hz} Hz"
            worst = max(worst, c.ratio)
        per_fixture.append(worst)
    assert max(per_fixture) == pytest.approx(0.958091, abs=1e-6)
    assert sorted(per_fixture) == pytest.approx(EXPECTED_THD, abs=1e-6)


def test_hn_within_tolerance_and_regression(measurements):
    per_fixture = []
    for _, _, _, pts in measurements:
        worst = 0.0
        for p in pts:
            for n in p.harmonics_dbfs:
                c = check_harmonic(p, n)
                if c is None:
                    continue
                assert c.ok, f"Hn{n} außerhalb B bei {p.freq_hz} Hz"
                worst = max(worst, c.ratio)
        per_fixture.append(worst)
    assert max(per_fixture) == pytest.approx(0.994840, abs=1e-6)
    assert sorted(per_fixture) == pytest.approx(EXPECTED_HN, abs=1e-6)


def test_noise_within_tolerance_and_regression(measurements):
    per_fixture = []
    for _, _, _, pts in measurements:
        worst = 0.0
        for p in pts:
            c = check_noise(p)
            if c is None:
                continue
            assert c.ok, f"Noise außerhalb B bei {p.freq_hz} Hz"
            worst = max(worst, c.ratio)
        per_fixture.append(worst)
    assert max(per_fixture) == pytest.approx(0.992611, abs=1e-6)
    assert sorted(per_fixture) == pytest.approx(EXPECTED_NOISE, abs=1e-6)


def test_rew_percent_values_on_quantum_grid(measurements):
    deviations = 0
    for _, _, _, pts in measurements:
        for p in pts:
            values = [p.rew_thd_pct, p.rew_noise_pct, *p.rew_harmonics_pct.values()]
            deviations += sum(not on_quantum_grid(v) for v in values)
    assert deviations == 0


def test_spl_offset_is_consistent_within_measurement_and_matches_one_candidate(measurements):
    """Konsistenztest (kein Provenienznachweis): Der aus den Zeilen abgeleitete Offset ist innerhalb
    einer Messung konstant (Spreizung <= 2 · 0,0015 dB) und passt zu genau einem Kandidaten."""
    candidates_used = set()
    for uuid, _, pct, pts in measurements:
        implied = [row[1] - p.fund_dbfs + _SQRT2_DB for p, row in zip(pts, pct.rows, strict=True)]
        assert max(implied) - min(implied) <= 2 * SPL_TOL, (
            f"Messung {uuid[:8]}: Offset nicht konstant"
        )
        fits = []
        for c in SPL_OFFSET_CANDIDATES:
            worst = max(
                abs(fund_spl(p.fund_dbfs, c) - row[1]) for p, row in zip(pts, pct.rows, strict=True)
            )
            if worst <= SPL_TOL:
                fits.append(c)
        assert len(fits) == 1, f"Messung {uuid[:8]}: passt zu {fits}"
        candidates_used.add(fits[0])
    assert candidates_used == set(SPL_OFFSET_CANDIDATES), "beide Offsets aus §8.2 müssen vorkommen"


def test_spl_check_detects_one_db_formula_error(measurements):
    """Die Prüfung ist scharf: ein Formelfehler von ±1 dB ergibt einen Fehler über der Schranke."""
    for uuid, _, pct, pts in measurements:
        implied = [row[1] - p.fund_dbfs + _SQRT2_DB for p, row in zip(pts, pct.rows, strict=True)]
        center = sum(implied) / len(implied)
        best = min(SPL_OFFSET_CANDIDATES, key=lambda c: abs(c - center))
        for shift in (1.0, -1.0):
            worst = max(
                abs(fund_spl(p.fund_dbfs, best) + shift - row[1])
                for p, row in zip(pts, pct.rows, strict=True)
            )
            assert worst > SPL_TOL, f"Messung {uuid[:8]}: ±1 dB Fehler bleibt unerkannt"


def test_pipeline_produces_report_for_every_fixture(analyzed):
    for curve in analyzed:
        rep = curve_report(curve)
        json.dumps(rep)  # darstellbar
        assert rep["n_points"] == len(curve.points)
        assert rep["spl_output"] == "unterdrückt"  # keine Kalibrierangabe in Git
        assert "NO_CALIBRATION" in rep["measurement_flags"]


def test_rew_thd_dbfs_inconsistent_in_seven_and_two_fixtures(analyzed):
    """§1 / §8.4: 7 von 9 Messungen sind fehlerhaft (Flag an jeder Zeile mit Harmonischen), 2 von
    9 konsistent.
    """
    full = none = 0
    for curve in analyzed:
        rows = [p for p in curve.points if p.has_harmonics]
        flagged = [REW_THD_DBFS_INCONSISTENT in p.quality_flags for p in rows]
        if all(flagged):
            full += 1
        elif not any(flagged):
            none += 1
    assert full == 7 and none == 2


def test_noise_limited_points_obey_threshold_rule(analyzed):
    """NOISE_LIMITED genau dann, wenn noise_dbfs >= fund_dbfs − 20 dB. Mindestens eine Messung
    betroffen.
    """
    total = 0
    for curve in analyzed:
        for p in curve.points:
            expected = p.noise_dbfs >= p.fund_dbfs - 20.0
            assert (NOISE_LIMITED in p.quality_flags) == expected
            total += expected
    assert total > 0


def test_all_git_fixtures_share_one_frequency_grid(analyzed):
    """Tatsache der Git-Fixtures: alle 9 Messungen haben dasselbe Raster (30 Zeilen, 20 Hz bis 16
    kHz).
    GRID_MISMATCH tritt damit zwischen diesen Fixtures nicht auf. Die §6-Beobachtung zu Rastern
    (L+R Feb 2, 33 Zeilen ab 10 Hz in einer früheren Auswertung) liegt nicht in Git und ist hier
    nicht prüfbar."""
    grids = {c.points and tuple(p.freq_hz for p in c.points) for c in analyzed}
    assert len(grids) == 1
    for i, a in enumerate(analyzed):
        for b in analyzed[i + 1:]:
            assert GRID_MISMATCH not in compare_curves(a, b).flags


def test_harmonic_set_mismatch_occurs_between_fixtures(analyzed):
    """Harmonischenmengen unterscheiden sich an gleichen Frequenzen (4 bis 12 Werte je Zeile)."""
    flagged = any("HARMONIC_SET_MISMATCH" in compare_curves(a, b).flags
                  for i, a in enumerate(analyzed) for b in analyzed[i + 1:])
    assert flagged


def test_comparison_report_serializes_for_all_pairs(analyzed):
    for i, a in enumerate(analyzed):
        for b in analyzed[i + 1:]:
            json.dumps(comparison_report(compare_curves(a, b)))
