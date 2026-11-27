"""Datenmodelle (Spezifikation 1.3, §3)."""

import dataclasses

import pytest
from rew_distortion.exceptions import InvalidDataLayoutError, InvalidValueError
from rew_distortion.models import DistortionCurve, DistortionPoint, MeasurementRef, UserInput
from rew_distortion.provenance import RawResponse

from synthetic import make_source


def _point(freq: float, **kw) -> DistortionPoint:
    base = dict(freq_hz=freq, fund_dbfs=-60.0, noise_dbfs=-90.0, rew_thd_pct=1.0,
                rew_noise_pct=0.1, rew_thd_dbfs_raw=-40.0)
    base.update(kw)
    return DistortionPoint(**base)


def test_user_input_defaults_to_unconfirmed():
    assert UserInput().spl_calibration_confirmed is False


def test_source_requires_all_five_raw_references():
    src = make_source()
    assert isinstance(src.raw_summary, RawResponse)
    with pytest.raises(TypeError):
        dataclasses.replace(src, raw_summary=b"kein RawResponse")  # type: ignore[arg-type]


def test_source_rejects_provenance_mismatch():
    """Veränderte Bytes scheitern bereits am RawResponse-Konstruktor (N8)."""
    src = make_source()
    with pytest.raises(ValueError):
        dataclasses.replace(src.raw_version, raw_bytes="verändert".encode("utf-8"))


def test_source_rejects_ppo_not_matching_request_path():
    """N6: ppo muss zum Abfrageparameter der Distortion-Antworten passen."""
    assert make_source(ppo=12).ppo == 12  # Pfad und ppo stimmen überein
    with pytest.raises(InvalidValueError):
        dataclasses.replace(make_source(), ppo=12)  # Pfade tragen ppo=3


def test_source_rejects_nonpositive_ppo():
    with pytest.raises(InvalidValueError):
        dataclasses.replace(make_source(), ppo=0)


def test_calibration_path_hidden_in_repr():
    src = make_source(mic_cal_path="SYNTH-CAL-PFAD")
    assert src.mic_cal_path == "SYNTH-CAL-PFAD"
    assert "SYNTH-CAL-PFAD" not in repr(src)


def test_curve_carries_ref_source_and_points():
    src = make_source()
    curve = DistortionCurve(ref=MeasurementRef(uuid=src.raw_summary.request_path, title="t"), source=src,
                            points=(_point(100.0), _point(200.0)))
    assert len(curve.points) == 2 and curve.quality_flags == ()


def test_curve_requires_strictly_increasing_frequencies():
    src = make_source()
    ref = MeasurementRef(uuid="u", title="t")
    with pytest.raises(InvalidValueError):
        DistortionCurve(ref=ref, source=src, points=(_point(100.0), _point(100.0)))
    with pytest.raises(InvalidValueError):
        DistortionCurve(ref=ref, source=src, points=(_point(200.0), _point(100.0)))


def test_curve_rejects_empty_points():
    with pytest.raises(InvalidDataLayoutError):
        DistortionCurve(ref=MeasurementRef(uuid="u", title="t"), source=make_source(), points=())


def test_point_rejects_nonpositive_frequency():
    with pytest.raises(InvalidValueError):
        _point(0.0)


def test_point_rejects_nonfinite_value():
    with pytest.raises(InvalidValueError):
        _point(100.0, noise_dbfs=float("nan"))


def test_point_harmonics_must_be_contiguous_from_two():
    with pytest.raises(InvalidDataLayoutError):
        _point(100.0, harmonics_dbfs={3: -50.0}, rew_harmonics_pct={3: 0.3})


def test_point_harmonic_maps_must_match():
    with pytest.raises(InvalidDataLayoutError):
        _point(100.0, harmonics_dbfs={2: -50.0}, rew_harmonics_pct={})


def test_point_is_immutable():
    with pytest.raises(dataclasses.FrozenInstanceError):
        _point(100.0).freq_hz = 5.0  # type: ignore[misc]


def test_has_harmonics_follows_harmonic_dict():
    assert _point(100.0).has_harmonics is False
    assert _point(100.0, harmonics_dbfs={2: -50.0}, rew_harmonics_pct={2: 0.3}).has_harmonics is True
