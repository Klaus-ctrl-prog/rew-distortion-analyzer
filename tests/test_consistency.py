"""Numerik, Konsistenz, Profil und SPL (Spezifikation 1.3, §5, §6)."""

import dataclasses
import math

import pytest
from rew_distortion.exceptions import InvalidValueError
from rew_distortion.models import DistortionPoint
from rew_distortion.validation.consistency import (
    HARMONIC_SET_MISMATCH,
    PROFILE_INCOMPLETE,
    THD_DIAG_BETWEEN_B_AND_2B,
    amplitude,
    check_harmonic,
    check_noise,
    check_thd,
    compare_profiles,
    fund_spl,
    harmonic_profile,
    hn_pct,
    noise_pct,
    rew_thd_dbfs_inconsistent,
    rew_thd_inconsistent,
    thd_between_b_and_2b,
    thd_db,
    thd_dbfs_from_harmonics,
    thd_pct_from_amplitudes,
    thd_zero_with_harmonics,
)


def _pt(harm: dict, fund=-60.0, noise=-100.0, rew_thd=None, rew_thd_dbfs=0.0) -> DistortionPoint:
    if rew_thd is None:
        rew_thd = (
            100 * math.sqrt(sum(amplitude(h, fund) ** 2 for h in harm.values())) if harm else 0.0
        )
    return DistortionPoint(
        freq_hz=1000.0,
        fund_dbfs=fund,
        noise_dbfs=noise,
        rew_thd_pct=rew_thd,
        rew_noise_pct=noise_pct(noise, fund),
        rew_thd_dbfs_raw=rew_thd_dbfs,
        harmonics_dbfs=harm,
        rew_harmonics_pct={n: hn_pct(h, fund) for n, h in harm.items()},
    )


def test_amplitude_and_pct_relation():
    assert amplitude(-80.0, -60.0) == pytest.approx(0.1)
    assert hn_pct(-80.0, -60.0) == pytest.approx(10.0)


def test_noise_pct_formula():
    assert noise_pct(-100.0, -60.0) == pytest.approx(100 * 10 ** (-40 / 20))


def test_thd_from_amplitudes_is_rss():
    assert thd_pct_from_amplitudes({2: 0.1, 3: 0.1}) == pytest.approx(100 * math.sqrt(0.02))


def test_thd_subset():
    amps = {2: 0.1, 3: 0.2, 4: 0.3}
    assert thd_pct_from_amplitudes(amps, frozenset({2, 4})) == pytest.approx(
        100 * math.sqrt(0.01 + 0.09)
    )


def test_thd_db_formula():
    assert thd_db(10.0) == pytest.approx(-20.0)


def test_thd_db_rejects_nonpositive():
    """N2: Nicht darstellbare THD (0) ergibt INVALID_VALUE statt eines unbehandelten ValueError."""
    with pytest.raises(InvalidValueError):
        thd_db(0.0)


def test_fund_spl_formula_offset_and_sqrt2():
    assert fund_spl(-60.0, 120.0) == pytest.approx(60.0 - 3.0103, abs=1e-4)


def test_check_thd_matches_own_computation():
    c = check_thd(_pt({2: -80.0, 3: -80.0}))
    assert c is not None and c.ok and c.diff == pytest.approx(0.0, abs=1e-12)


def test_no_thd_check_without_harmonics():
    assert check_thd(_pt({})) is None


def test_no_harmonic_or_noise_check_for_rew_zero():
    p = dataclasses.replace(_pt({2: -80.0}), rew_harmonics_pct={2: 0.0}, rew_noise_pct=0.0)
    assert check_harmonic(p, 2) is None
    assert check_noise(p) is None


def test_zero_rew_thd_with_harmonics_is_marked_not_checked():
    p = dataclasses.replace(_pt({2: -80.0}), rew_thd_pct=0.0)
    assert thd_zero_with_harmonics(p) is True
    assert check_thd(p) is None


def test_rew_thd_inconsistent_above_two_bounds():
    assert rew_thd_inconsistent(_pt({2: -80.0, 3: -80.0}, rew_thd=20.0)) is True
    assert rew_thd_inconsistent(_pt({2: -80.0, 3: -80.0})) is False


def test_diagnostic_between_b_and_2b():
    base = _pt({2: -80.0, 3: -80.0})
    c = check_thd(base)
    shifted = dataclasses.replace(base, rew_thd_pct=c.calc - 1.5 * c.bound)
    assert thd_between_b_and_2b(shifted) is True
    assert rew_thd_inconsistent(shifted) is False
    assert thd_between_b_and_2b(base) is False


def test_diagnostic_code_is_named_constant():
    assert THD_DIAG_BETWEEN_B_AND_2B == "THD_DIAG_BETWEEN_B_AND_2B"


def test_thd_dbfs_from_harmonics_is_power_sum():
    p = _pt({2: -50.0, 3: -55.0})
    assert thd_dbfs_from_harmonics(p) == pytest.approx(10 * math.log10(10 ** -5 + 10 ** -5.5))


def test_rew_thd_dbfs_inconsistent_threshold_one_db():
    base = _pt({2: -50.0, 3: -55.0})
    good = dataclasses.replace(base, rew_thd_dbfs_raw=thd_dbfs_from_harmonics(base) + 0.9)
    bad = dataclasses.replace(base, rew_thd_dbfs_raw=thd_dbfs_from_harmonics(base) + 1.1)
    assert rew_thd_dbfs_inconsistent(good) is False
    assert rew_thd_dbfs_inconsistent(bad) is True


def test_profile_shares_sum_to_one_with_h3():
    prof = harmonic_profile(_pt({2: -70.0, 3: -75.0, 4: -80.0, 5: -90.0}))
    assert abs(sum(prof.shares.values()) - 1) <= 1e-12
    assert abs(prof.even + prof.odd - 1) <= 1e-12
    assert prof.h2_h3_db == pytest.approx(5.0)


def test_profile_incomplete_for_h2_only():
    prof = harmonic_profile(_pt({2: -70.0}))
    assert PROFILE_INCOMPLETE in prof.flags
    assert prof.shares is None and prof.even is None and prof.odd is None and prof.h2_h3_db is None
    assert prof.harmonic_set == frozenset({2})


def test_no_profile_without_harmonics():
    assert harmonic_profile(_pt({})) is None


def test_comparison_recomputes_on_common_set():
    full = harmonic_profile(
        _pt({2: -70.0, 3: -75.0, 4: -80.0, 5: -85.0, 6: -90.0, 7: -95.0, 8: -100.0, 9: -105.0})
    )
    short = harmonic_profile(_pt({2: -70.0, 3: -75.0, 4: -80.0}))
    cmp = compare_profiles(full, short)
    assert HARMONIC_SET_MISMATCH in cmp.flags
    assert cmp.common == frozenset({2, 3, 4})
    assert cmp.thd_pct_first == pytest.approx(
        thd_pct_from_amplitudes(full.amplitudes, frozenset({2, 3, 4}))
    )
    assert cmp.thd_pct_second == pytest.approx(
        thd_pct_from_amplitudes(short.amplitudes, frozenset({2, 3, 4}))
    )
    assert abs(sum(cmp.shares_first.values()) - 1) <= 1e-12
    assert cmp.even_first is not None and cmp.h2_h3_db_first is not None


def test_comparison_with_common_h2_only_keeps_thd_but_drops_profile_quantities():
    """S∩ = {2}: THD wird auf S∩ berechnet; Anteile, even, odd, H2_H3 entfallen (§5.3)."""
    a = harmonic_profile(_pt({2: -70.0, 3: -75.0, 4: -80.0}))
    b = harmonic_profile(_pt({2: -70.0}))
    cmp = compare_profiles(a, b)
    assert PROFILE_INCOMPLETE in cmp.flags and HARMONIC_SET_MISMATCH in cmp.flags
    assert cmp.thd_pct_first == pytest.approx(100 * amplitude(-70.0, -60.0))
    assert cmp.thd_pct_second == pytest.approx(100 * amplitude(-70.0, -60.0))
    assert cmp.shares_first is None and cmp.even_first is None and cmp.h2_h3_db_first is None
