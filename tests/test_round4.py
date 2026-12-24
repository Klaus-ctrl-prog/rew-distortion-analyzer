"""Korrekturen Runde 4: N9 bis N14, Berichtsangaben (N10), Platzhalter (Entscheidung 3).

Alle Eingaben synthetisch. Keine Dateien unter tests/fixtures/ werden geändert.
"""

import dataclasses
import json

import pytest
from rew_distortion.analysis import analyze_curve, analyze_point
from rew_distortion.exceptions import InvalidDataLayoutError, InvalidValueError
from rew_distortion.models import DistortionPoint, MeasurementRef, UserInput
from rew_distortion.parsers import load_json
from rew_distortion.provenance import RawResponse
from rew_distortion.quality.rules import measurement_flags
from rew_distortion.report import comparison_report, curve_report
from rew_distortion.compare import compare_curves
from rew_distortion.validation.consistency import (
    NOISE_REW_ZERO,
    thd_db,
    thd_dbfs_from_harmonics,
)

from synthetic import make_source

HUGE = 10 ** 400


# --- N9: Stellenzahl und Verschachtelung ---

def test_integer_beyond_python_digit_limit_is_invalid_value():
    """Python begrenzt Ganzzahlen auf 4300 Stellen (ValueError). Das muss INVALID_VALUE werden."""
    raw = b'{"x": ' + b"9" * 5000 + b"}"
    with pytest.raises(InvalidValueError):
        load_json(raw)


def test_deep_nesting_is_layout_error():
    raw = b"[" * 200000 + b"]" * 200000
    with pytest.raises(InvalidDataLayoutError):
        load_json(raw)


# --- N10: Berichtsangaben mit betroffenen Werten ---

def _curve_with_threshold():
    p = DistortionPoint(freq_hz=1000.0, fund_dbfs=-60.0, noise_dbfs=-45.0, rew_thd_pct=20.0,
                        rew_noise_pct=0.5, rew_thd_dbfs_raw=-30.0,
                        harmonics_dbfs={2: -50.0, 3: -55.0}, rew_harmonics_pct={2: 0.3, 3: 0.1})
    return analyze_curve(MeasurementRef("u1", "t"), make_source(), (p,),
                         UserInput(spl_calibration_confirmed=True), noise_threshold_db=20.0)


def test_report_names_rew_value_and_bound_for_thd_check():
    entry = curve_report(_curve_with_threshold())["points"][0]
    assert entry["thd_check"] is not None
    assert {"own_pct", "rew_pct", "diff", "bound_B"} <= set(entry["thd_check"])
    assert entry["thd_check"]["rew_pct"] == 20.0


def test_report_names_dbfs_value_and_raw_value():
    entry = curve_report(_curve_with_threshold())["points"][0]
    assert entry["rew_thd_dbfs_raw"] == -30.0
    assert entry["thd_dbfs_from_harmonics"] == pytest.approx(
        thd_dbfs_from_harmonics(_curve_with_threshold().points[0])
    )


def test_report_names_threshold_for_noise_limited():
    curve = _curve_with_threshold()
    entry = curve_report(curve)["points"][0]
    assert entry["noise_limited"]["threshold_db"] == 20.0
    assert entry["noise_limited"]["flagged"] is True
    assert curve_report(curve)["noise_threshold_db"] == 20.0


def test_report_gives_harmonic_values_and_own_values():
    h = curve_report(_curve_with_threshold())["points"][0]["harmonics"]
    assert h[2]["dbfs"] == -50.0 and h[2]["rew_pct"] == 0.3 and h[2]["own_pct"] > 0


def test_comparison_report_contains_point_details_with_values():
    a = _curve_with_threshold()
    rep = comparison_report(compare_curves(a, a))
    pt = rep["points"][0]
    assert (
        pt["first"]["rew_thd_pct"] == 20.0 and pt["second"]["noise_limited"]["threshold_db"] == 20.0
    )
    assert rep["first_noise_threshold_db"] == 20.0 and rep["second_noise_threshold_db"] == 20.0


# --- N11: Diagnose kippt nicht den Zeilenwert ---

def test_extreme_common_level_is_not_rejected_by_diagnostic():
    """fund = Hn = −4000 dBFS: a_n = 1, Zeile bleibt gültig, dBFS-Diagnose wird berechnet."""
    p = DistortionPoint(freq_hz=1000.0, fund_dbfs=-4000.0, noise_dbfs=-4100.0, rew_thd_pct=0.0,
                        rew_noise_pct=0.0, rew_thd_dbfs_raw=-3995.0,
                        harmonics_dbfs={2: -4000.0}, rew_harmonics_pct={2: 100.0})
    out = analyze_point(p, 20.0)
    assert out.thd_pct == pytest.approx(100.0)
    assert thd_dbfs_from_harmonics(p) == pytest.approx(-4000.0)


def test_log_domain_diagnostic_matches_absolute_formula_for_ordinary_values():
    p = DistortionPoint(freq_hz=1000.0, fund_dbfs=-60.0, noise_dbfs=-100.0, rew_thd_pct=1.0,
                        rew_noise_pct=0.1, rew_thd_dbfs_raw=-48.8,
                        harmonics_dbfs={2: -50.0, 3: -55.0}, rew_harmonics_pct={2: 0.3, 3: 0.1})
    absolute = 10 * (__import__("math").log10(10 ** (-5) + 10 ** (-5.5)))
    assert thd_dbfs_from_harmonics(p) == pytest.approx(absolute, abs=1e-9)


# --- N12: direkte Modellkonstruktion ---

def test_sample_rate_must_be_finite_in_model():
    with pytest.raises(InvalidValueError):
        dataclasses.replace(make_source(), sample_rate=float("nan"))


def test_oversized_offset_is_nonfinite_so_no_calibration():
    """Übergroße Ganzzahl als spl_offset_db wird zu ±inf normalisiert und führt zu
    NO_CALIBRATION.
    """
    src = dataclasses.replace(make_source(), spl_offset_db=HUGE)
    assert src.spl_offset_db == float("inf")
    flags = measurement_flags(src, UserInput(spl_calibration_confirmed=True))
    assert "NO_CALIBRATION" in flags


def test_oversized_noise_threshold_is_value_error_not_overflow():
    from rew_distortion.quality.rules import noise_limited
    p = DistortionPoint(freq_hz=1000.0, fund_dbfs=-60.0, noise_dbfs=-100.0, rew_thd_pct=0.0,
                        rew_noise_pct=0.0, rew_thd_dbfs_raw=0.0)
    with pytest.raises(ValueError):
        noise_limited(p, HUGE)


# --- N13: Noise = 0 auch ohne Harmonische ---

def test_noise_zero_without_harmonics_marked_in_curve():
    p = DistortionPoint(freq_hz=1000.0, fund_dbfs=-60.0, noise_dbfs=-100.0, rew_thd_pct=0.0,
                        rew_noise_pct=0.0, rew_thd_dbfs_raw=0.0)
    out = analyze_point(p, 20.0)
    assert NOISE_REW_ZERO in out.diagnostics


# --- N14: sehr kleine positive Werte ---

def test_thd_db_of_denormal_positive_value_is_finite():
    value = thd_db(5e-322)
    assert value == value and value < 0  # endlich, negativ


# --- Platzhalter (Entscheidung 3) ---


def test_placeholders_are_marked_in_report():
    src = dataclasses.replace(make_source(), placeholder_fields=("rew_version", "sample_rate"))
    raw = RawResponse.from_bytes(
        "/measurements/x", 200, "2026-11-27T09:00:00+00:00", b"{}", placeholder=True
    )
    src = dataclasses.replace(src, raw_measurement_list=raw)
    p = DistortionPoint(
        freq_hz=1000.0,
        fund_dbfs=-60.0,
        noise_dbfs=-100.0,
        rew_thd_pct=0.0,
        rew_noise_pct=0.0,
        rew_thd_dbfs_raw=0.0,
    )
    curve = analyze_curve(MeasurementRef("u", "t"), src, (p,), UserInput(), 20.0)
    rep = curve_report(curve)
    assert rep["metadata_placeholders"] == ["rew_version", "sample_rate"]
    assert rep["provenance"]["raw_measurement_list"]["placeholder"] is True
    assert rep["provenance"]["raw_version"]["placeholder"] is False
    json.dumps(rep)
