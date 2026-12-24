"""Analyse, Vergleich und Bericht mit synthetischen Daten (Spezifikation 1.3, §5.3, §6, §6.1, §7).

Befund 11 (Projektleiter-Entscheidung Runde 3): Null-Fälle werden gekennzeichnet, nicht geprüft.
"""

import dataclasses
import json

import pytest
from rew_distortion.analysis import analyze_curve, analyze_point, spl_values
from rew_distortion.compare import apply_set_flags, compare_curves
from rew_distortion.models import DistortionPoint, MeasurementRef, UserInput
from rew_distortion.quality.rules import DUPLICATE_TITLE, NOISE_LIMITED, NO_HARMONICS
from rew_distortion.report import comparison_report, curve_report
from rew_distortion.validation.consistency import (
    HN_REW_ZERO,
    NOISE_REW_ZERO,
    THD_REW_ZERO_WITH_HARMONICS,
    amplitude,
    hn_pct,
    noise_pct,
    thd_pct_from_amplitudes,
)

from synthetic import make_source


def _row(freq, fund=-60.0, noise=-100.0, harm=None, rew_thd=None, rew_noise=None, rew_harm=None):
    harm = harm or {}
    computed_thd = (
        100 * (sum(amplitude(h, fund) ** 2 for h in harm.values()) ** 0.5) if harm else 0.0
    )
    return DistortionPoint(
        freq_hz=freq,
        fund_dbfs=fund,
        noise_dbfs=noise,
        rew_thd_pct=computed_thd if rew_thd is None else rew_thd,
        rew_noise_pct=noise_pct(noise, fund) if rew_noise is None else rew_noise,
        rew_thd_dbfs_raw=0.0,
        harmonics_dbfs=harm,
        rew_harmonics_pct=rew_harm
        if rew_harm is not None
        else {n: hn_pct(h, fund) for n, h in harm.items()},
    )


def _curve(uuid, title, freqs, harm_for=lambda f: {2: -80.0, 3: -85.0}, **src):
    raw_points = tuple(_row(f, harm=harm_for(f)) for f in freqs)
    return analyze_curve(MeasurementRef(uuid, title), make_source(**src), raw_points,
                         UserInput(spl_calibration_confirmed=True), noise_threshold_db=20.0)


def test_analyze_point_sets_thd_count_profile_and_flags():
    p = analyze_point(_row(1000.0, harm={2: -80.0, 3: -85.0}), 20.0)
    assert p.thd_harmonic_count == 2
    assert p.thd_pct == pytest.approx(
        thd_pct_from_amplitudes({2: amplitude(-80, -60), 3: amplitude(-85, -60)})
    )
    assert p.profile is not None and abs(p.profile.even + p.profile.odd - 1) <= 1e-12


def test_analyze_point_no_harmonics():
    p = analyze_point(_row(1000.0), 20.0)
    assert p.thd_pct is None and p.thd_harmonic_count == 0 and p.profile is None
    assert NO_HARMONICS in p.quality_flags


def test_analyze_does_not_change_raw_values():
    raw = _row(1000.0, harm={2: -80.0, 3: -85.0})
    p = analyze_point(raw, 20.0)
    assert p.harmonics_dbfs == raw.harmonics_dbfs and p.rew_thd_pct == raw.rew_thd_pct


# --- Befund 11: Null-Fälle werden gekennzeichnet, nicht geprüft ---

def test_rew_thd_zero_with_harmonics_is_marked():
    p = analyze_point(_row(1000.0, harm={2: -80.0}, rew_thd=0.0, rew_harm={2: 0.0}), 20.0)
    assert THD_REW_ZERO_WITH_HARMONICS in p.diagnostics
    assert HN_REW_ZERO in p.diagnostics


def test_noise_zero_with_harmonics_is_marked():
    p = analyze_point(_row(1000.0, harm={2: -80.0}, rew_noise=0.0), 20.0)
    assert NOISE_REW_ZERO in p.diagnostics


def test_noise_zero_without_harmonics_is_marked():
    """N13 (Entscheidung Runde 4): Noise = 0 wird auch bei Zeilen ohne Harmonische
    gekennzeichnet.
    """
    p = analyze_point(_row(1000.0, rew_noise=0.0), 20.0)
    assert NOISE_REW_ZERO in p.diagnostics


def test_zero_cases_do_not_change_values():
    raw = _row(1000.0, harm={2: -80.0}, rew_noise=0.0, rew_harm={2: 0.0})
    p = analyze_point(raw, 20.0)
    assert (
        p.noise_dbfs == raw.noise_dbfs
        and p.rew_noise_pct == 0.0
        and p.rew_harmonics_pct == {2: 0.0}
    )


# --- SPL-Gating ---


def test_spl_gated_without_confirmation():
    src = make_source()
    curve = analyze_curve(
        MeasurementRef("u", "t"),
        src,
        (_row(1000.0, harm={2: -80.0}),),
        UserInput(spl_calibration_confirmed=False),
        20.0,
    )
    assert spl_values(curve) is None


def test_spl_output_when_confirmed():
    curve = _curve("u", "t", [1000.0])
    values = spl_values(curve)
    assert values is not None and len(values) == 1
    assert values[0] == pytest.approx(-60.0 + 120.0 - 3.0103, abs=1e-4)


def test_spl_suppressed_without_calibration_even_if_confirmed():
    curve = _curve("u", "t", [1000.0], mic_cal_path="No cal file")
    assert spl_values(curve) is None


# --- Vergleich ---

def test_comparison_common_frequencies_and_grid_flag():
    a = _curve("u1", "a", [100.0, 200.0, 300.0])
    b = _curve("u2", "b", [200.0, 300.0, 400.0])
    cmp = compare_curves(a, b)
    assert cmp.common_freqs == (200.0, 300.0)
    assert "GRID_MISMATCH" in cmp.flags


def test_comparison_harmonic_set_mismatch_recomputes_on_common_set():
    a = _curve("u1", "a", [100.0], harm_for=lambda f: {2: -70.0, 3: -75.0, 4: -80.0})
    b = _curve("u2", "b", [100.0], harm_for=lambda f: {2: -70.0})
    cmp = compare_curves(a, b)
    assert "HARMONIC_SET_MISMATCH" in cmp.flags
    assert "PROFILE_INCOMPLETE" in cmp.flags  # N3d: auf Vergleichsebene sichtbar
    profile_cmp = cmp.points[0].profile
    assert profile_cmp is not None and profile_cmp.common == frozenset({2})
    assert profile_cmp.thd_pct_first == pytest.approx(100 * amplitude(-70.0, -60.0))


def test_comparison_noise_share_over_common_frequencies():
    a = _curve("u1", "a", [100.0, 200.0])
    b = _curve("u2", "b", [100.0, 200.0])
    assert compare_curves(a, b).share_noise_limited == 0.0
    noisy = dataclasses.replace(
        a, points=(dataclasses.replace(a.points[0], quality_flags=(NOISE_LIMITED,)), a.points[1])
    )
    cmp = compare_curves(noisy, b)
    assert cmp.n_noise_limited == 1 and cmp.share_noise_limited == 50.0


def test_comparison_without_common_frequencies_has_no_share():
    """N5: Ohne gemeinsame Frequenzen wird kein Ersatzwert ausgegeben."""
    a = _curve("u1", "a", [100.0])
    b = _curve("u2", "b", [200.0])
    cmp = compare_curves(a, b)
    assert cmp.common_freqs == () and cmp.share_noise_limited is None
    assert comparison_report(cmp)["share_noise_limited"] is None


def test_comparison_points_carry_both_sides_flags():
    """N3b: Punkt-Hinweise beider Kurven erscheinen im Vergleichsbericht."""
    a = _curve("u1", "a", [100.0])
    a = dataclasses.replace(
        a, points=(dataclasses.replace(a.points[0], quality_flags=(NOISE_LIMITED,)),)
    )
    b = _curve("u2", "b", [100.0])
    rep = comparison_report(compare_curves(a, b))
    assert rep["points"][0]["first_flags"] == [NOISE_LIMITED]
    assert NOISE_LIMITED not in rep["points"][0]["second_flags"]


def test_comparison_report_contains_recomputed_shares_and_quantities():
    """N3c: Anteile, even/odd und H2_H3 auf S∩ erscheinen im Bericht."""
    a = _curve("u1", "a", [100.0], harm_for=lambda f: {2: -70.0, 3: -75.0, 4: -80.0})
    b = _curve("u2", "b", [100.0], harm_for=lambda f: {2: -70.0, 3: -76.0})
    pt = comparison_report(compare_curves(a, b))["points"][0]
    assert pt["common_set"] == [2, 3]
    assert pt["shares_first"] is not None and abs(sum(pt["shares_first"].values()) - 1) <= 1e-12
    assert pt["even_first"] is not None and pt["h2_h3_db_second"] is not None


def test_duplicate_title_flag_set_level():
    a = _curve("u1", "gleich", [100.0])
    b = _curve("u2", "gleich", [100.0])
    c = _curve("u3", "anders", [100.0])
    out = apply_set_flags((a, b, c))
    assert DUPLICATE_TITLE in out[0].quality_flags and DUPLICATE_TITLE in out[1].quality_flags
    assert DUPLICATE_TITLE not in out[2].quality_flags


# --- Bericht ---

def test_curve_report_structure_and_no_private_paths():
    curve = _curve("u1", "t", [1000.0], mic_cal_path="SYNTH-CAL-PFAD")
    rep = curve_report(curve)
    text = json.dumps(rep)
    assert rep["n_points"] == 1 and "share_noise_limited" in rep
    assert set(rep["provenance"]) == {"raw_version", "raw_measurement_list", "raw_summary",
                                      "raw_distortion_dbfs", "raw_distortion_pct"}
    assert "SYNTH-CAL-PFAD" not in text
    assert "spl_db" in rep["points"][0]


def test_curve_report_without_spl_has_no_spl_field():
    rep = curve_report(_curve("u1", "t", [1000.0], mic_cal_path="No cal file"))
    assert rep["spl_output"] == "unterdrückt"
    assert "spl_db" not in rep["points"][0]


def test_curve_report_names_harmonics_below_noise_and_zero_harmonics():
    """N3a: Die betroffenen Harmonischen stehen im Bericht; REW-Nullwerte werden benannt."""
    p = _row(1000.0, noise=-90.0, harm={2: -95.0, 3: -80.0}, rew_harm={2: 0.0, 3: 0.5})
    curve = analyze_curve(MeasurementRef("u", "t"), make_source(), (p,),
                          UserInput(spl_calibration_confirmed=True), 20.0)
    entry = curve_report(curve)["points"][0]
    assert entry["harmonics_below_noise"] == [2]
    assert entry["rew_zero_harmonics"] == [2]
