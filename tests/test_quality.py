"""Qualitätsregeln (Spezifikation 1.3, §5.2, §6, §8.4). Die NOISE_LIMITED-Schwelle ist OFFEN und
wird übergeben.
"""

from typing import Any
import dataclasses

import pytest
from rew_distortion.models import DistortionPoint, UserInput
from rew_distortion.quality.rules import (
    CALIBRATION_UNCONFIRMED,
    GRID_MISMATCH,
    HARMONIC_BELOW_NOISE,
    NO_CALIBRATION,
    NO_HARMONICS,
    NOISE_LIMITED,
    PPO_UNVERIFIED,
    VERSION_MIX,
    comparison_grid_flags,
    harmonics_below_noise,
    measurement_flags,
    noise_limited,
    noise_limited_share,
    point_flags,
    spl_output_allowed,
)
from rew_distortion.validation.consistency import PROFILE_INCOMPLETE, REW_THD_DBFS_INCONSISTENT
from rew_distortion.models import DistortionCurve, MeasurementRef

from synthetic import make_source


def _pt(**kw) -> DistortionPoint:
    base: dict[str, Any] = dict(freq_hz=1000.0, fund_dbfs=-60.0, noise_dbfs=-100.0, rew_thd_pct=0.0,
                rew_noise_pct=0.0, rew_thd_dbfs_raw=0.0)
    base.update(kw)
    return DistortionPoint(**base)


def test_no_harmonics_flag_for_length_four_row():
    assert NO_HARMONICS in point_flags(_pt(), 20.0)


def test_noise_limited_within_threshold():
    assert noise_limited(_pt(noise_dbfs=-45.0), 20.0) is True           # -45 >= -80
    assert NOISE_LIMITED in point_flags(_pt(noise_dbfs=-45.0), 20.0)


def test_not_noise_limited_below_threshold():
    assert noise_limited(_pt(noise_dbfs=-100.0), 20.0) is False


@pytest.mark.parametrize("bad", [None, "20", True, float("nan")])
def test_threshold_must_be_explicit_number(bad):
    with pytest.raises((TypeError, ValueError)):
        noise_limited(_pt(), bad)


def test_harmonic_below_noise_reports_only_those_orders():
    p = _pt(
        noise_dbfs=-90.0, harmonics_dbfs={2: -95.0, 3: -80.0}, rew_harmonics_pct={2: 0.1, 3: 0.1}
    )
    assert harmonics_below_noise(p) == (2,)
    assert HARMONIC_BELOW_NOISE in point_flags(p, 20.0)


def test_profile_incomplete_is_a_point_flag_for_h2_only():
    p = _pt(harmonics_dbfs={2: -70.0}, rew_harmonics_pct={2: 0.1})
    assert PROFILE_INCOMPLETE in point_flags(p, 20.0)


def test_no_profile_incomplete_with_h3():
    p = _pt(harmonics_dbfs={2: -70.0, 3: -75.0}, rew_harmonics_pct={2: 0.1, 3: 0.1})
    assert PROFILE_INCOMPLETE not in point_flags(p, 20.0)


def test_thd_dbfs_flag_on_point():
    p = _pt(
        harmonics_dbfs={2: -50.0, 3: -55.0},
        rew_harmonics_pct={2: 0.3, 3: 0.1},
        rew_thd_dbfs_raw=-40.0,
    )
    assert REW_THD_DBFS_INCONSISTENT in point_flags(p, 20.0)


def test_measurement_flags_no_calibration_cases():
    user = UserInput(spl_calibration_confirmed=True)
    assert NO_CALIBRATION in measurement_flags(make_source(mic_cal_path="No cal file"), user)
    assert NO_CALIBRATION in measurement_flags(make_source(mic_cal_path=None), user)
    assert NO_CALIBRATION in measurement_flags(make_source(spl_offset_db=None), user)
    assert NO_CALIBRATION in measurement_flags(make_source(spl_offset_db=float("nan")), user)
    assert NO_CALIBRATION in measurement_flags(make_source(spl_offset_db=float("inf")), user)


def test_calibration_unconfirmed_when_not_confirmed():
    flags = measurement_flags(make_source(), UserInput(spl_calibration_confirmed=False))
    assert CALIBRATION_UNCONFIRMED in flags and NO_CALIBRATION not in flags
    assert spl_output_allowed(flags) is False


def test_spl_allowed_when_confirmed_and_calibrated():
    flags = measurement_flags(make_source(), UserInput(spl_calibration_confirmed=True))
    assert flags == () and spl_output_allowed(flags) is True


def test_ppo_unverified_for_other_ppo():
    flags = measurement_flags(make_source(ppo=12), UserInput(spl_calibration_confirmed=True))
    assert PPO_UNVERIFIED in flags


def test_no_calibration_hides_spl_even_when_confirmed():
    flags = measurement_flags(
        make_source(mic_cal_path="No cal file"), UserInput(spl_calibration_confirmed=True)
    )
    assert spl_output_allowed(flags) is False


def test_noise_share_counts_all_points_including_no_harmonics():
    pts = (
        _pt(freq_hz=100.0, noise_dbfs=-45.0, quality_flags=(NOISE_LIMITED,)),
        _pt(freq_hz=200.0),
        _pt(freq_hz=300.0),
        _pt(freq_hz=400.0),
    )
    assert noise_limited_share(pts) == (1, 25.0)


def test_comparison_grid_and_version_mix():
    a = DistortionCurve(
        ref=MeasurementRef("u1", "a"),
        source=make_source(rew_version="V5.40"),
        points=(_pt(freq_hz=100.0), _pt(freq_hz=200.0)),
    )
    b = DistortionCurve(
        ref=MeasurementRef("u2", "b"),
        source=make_source(rew_version="V5.20.13"),
        points=(_pt(freq_hz=100.0), _pt(freq_hz=300.0)),
    )
    flags = comparison_grid_flags(a, b)
    assert GRID_MISMATCH in flags and VERSION_MIX in flags


def test_apply_flags_keeps_values():
    p = _pt(
        noise_dbfs=-45.0,
        harmonics_dbfs={2: -50.0},
        rew_harmonics_pct={2: 0.3},
        rew_thd_dbfs_raw=-40.0,
    )
    flagged = dataclasses.replace(p, quality_flags=point_flags(p, 20.0))
    assert dataclasses.replace(flagged, quality_flags=()) == dataclasses.replace(
        p, quality_flags=()
    )


# --- REW_PRE_540 (Spezifikation §14.3, Version 1.5) ---------------------------------------


@pytest.mark.parametrize(
    "version,expected",
    [
        ("V5.20.13", "pre"),
        ("V5.39", "pre"),
        ("V4.99.1", "pre"),
        ("V5.40 beta 115", None),
        ("5.40 Beta 154", None),
        ("V5.40", None),
        ("V5.41.2", None),
        ("V6.0", None),
        ("", "unknown"),
        ("REW neu", "unknown"),
        ("V5.40 beta 115 extra", "unknown"),
    ],
)
def test_rew_version_flags(version, expected):
    from rew_distortion.quality.rules import (
        REW_PRE_540,
        REW_VERSION_UNKNOWN,
        rew_version_at_least_540,
    )

    assert rew_version_at_least_540(version) is (expected is None)
    flags = measurement_flags(
        make_source(rew_version=version), UserInput(spl_calibration_confirmed=True)
    )
    assert (REW_PRE_540 in flags) is (expected == "pre")
    assert (REW_VERSION_UNKNOWN in flags) is (expected == "unknown")
    assert spl_output_allowed(flags) is True  # nur Hinweis, sperrt keine SPL-Ausgabe


def test_rew_pre_540_non_string_is_not_proven():
    from rew_distortion.quality.rules import rew_version_at_least_540

    assert rew_version_at_least_540(None) is False
    assert rew_version_at_least_540(5.4) is False


def test_rew_version_unknown_for_missing_version():
    from rew_distortion.quality.rules import REW_PRE_540, REW_VERSION_UNKNOWN

    flags = measurement_flags(
        make_source(rew_version=None), UserInput(spl_calibration_confirmed=True)
    )
    assert REW_VERSION_UNKNOWN in flags
    assert REW_PRE_540 not in flags
