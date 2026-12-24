"""Datenmodelle (Spezifikation 1.3, §3)."""

from typing import Any
import dataclasses

import pytest
from rew_distortion.exceptions import InvalidDataLayoutError, InvalidValueError
from rew_distortion.models import DistortionCurve, DistortionPoint, MeasurementRef, UserInput
from rew_distortion.provenance import RawResponse

from synthetic import SYNTH_UUID, TS, make_source


def _point(freq: float, **kw) -> DistortionPoint:
    base: dict[str, Any] = dict(freq_hz=freq, fund_dbfs=-60.0, noise_dbfs=-90.0, rew_thd_pct=1.0,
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


def test_source_with_huge_ppo_is_invalid_value_not_valueerror():
    # Direkt konstruierte Quelle mit sehr großem ppo: str() darf kein rohes ValueError auslösen.
    with pytest.raises(InvalidValueError):
        dataclasses.replace(make_source(), ppo=10 ** 5000)


def test_source_rejects_nonpositive_ppo():
    with pytest.raises(InvalidValueError):
        dataclasses.replace(make_source(), ppo=0)


_UNIT = {"dbfs": "dBFS", "pct": "percent"}
_FIELD = {"dbfs": "raw_distortion_dbfs", "pct": "raw_distortion_pct"}


def _source_with_query(side: str, query: str):
    """Quelle mit einem der beiden Distortion-Pfade; ``query`` steht nach ``unit=…`` (leer = kein
    Zusatz).
    """
    path = f"/measurements/{SYNTH_UUID}/distortion?unit={_UNIT[side]}" + (
        f"&{query}" if query else ""
    )
    raw = RawResponse.from_bytes(path, 200, TS, b"{}")
    changes: dict[str, Any] = {_FIELD[side]: raw}
    return dataclasses.replace(make_source(), **changes)


@pytest.mark.parametrize("side", ["dbfs", "pct"])
@pytest.mark.parametrize("query", ["ppo=3", "PPO=3", "ppo=%33"])
def test_source_accepts_ppo_variants_with_matching_value(side, query):
    # Name case-insensitiv, URL-kodierte Ziffer wird zu 3 dekodiert; Werte bleiben kanonisch.
    assert _source_with_query(side, query).ppo == 3


@pytest.mark.parametrize("side", ["dbfs", "pct"])
def test_overlong_ppo_digit_string_is_invalid_value_not_valueerror(side):
    with pytest.raises(InvalidValueError):
        _source_with_query(side, "ppo=" + "1" * 5000)


@pytest.mark.parametrize("side", ["dbfs", "pct"])
@pytest.mark.parametrize("query", [
    "ppo=3.5", "ppo=3abc", "ppo=3,4", "ppo=03", "ppo=0", "ppo=-3", "ppo=+3", "ppo=",
    " ppo=3", "ppo=3%20", "ppo=%203", "ppo=%2B3", "ppo=%30%33",
])
def test_invalid_ppo_value_rejected(side, query):
    with pytest.raises(InvalidValueError):
        _source_with_query(side, query)


@pytest.mark.parametrize("side", ["dbfs", "pct"])
@pytest.mark.parametrize("query", [
    "",                       # fehlender Parameter
    "ppo=3&ppo=3",            # doppelt, gleicher Wert
    "ppo=3&PPO=3",            # doppelt, abweichende Schreibweise des Namens
    "ppo=3&p%70o=3",          # doppelt, URL-kodierter Name
])
def test_missing_or_duplicate_ppo_rejected(side, query):
    with pytest.raises(InvalidValueError):
        _source_with_query(side, query)


@pytest.mark.parametrize("side", ["dbfs", "pct"])
@pytest.mark.parametrize("query", ["PPO=12", "p%70o=12", "P%50O=12"])
def test_case_and_encoding_variants_are_recognised_as_ppo(side, query):
    # Abweichende Schreibweise wird erkannt und verglichen, nicht übersehen: 12 != 3.
    with pytest.raises(InvalidValueError):
        _source_with_query(side, query)


@pytest.mark.parametrize("side", ["dbfs", "pct"])
@pytest.mark.parametrize("path", ["//[x", "http://[x/?ppo=3"])
def test_unparseable_request_path_is_invalid_value(side, path):
    # urlsplit wirft für diese Pfade ValueError; ausgegeben werden muss InvalidValueError.
    raw = RawResponse.from_bytes(path, 200, TS, b"{}")
    with pytest.raises(InvalidValueError):
        dataclasses.replace(make_source(), **{_FIELD[side]: raw})


def test_calibration_path_hidden_in_repr():
    src = make_source(mic_cal_path="SYNTH-CAL-PFAD")
    assert src.mic_cal_path == "SYNTH-CAL-PFAD"
    assert "SYNTH-CAL-PFAD" not in repr(src)


def test_curve_carries_ref_source_and_points():
    src = make_source()
    curve = DistortionCurve(
        ref=MeasurementRef(uuid=src.raw_summary.request_path, title="t"),
        source=src,
        points=(_point(100.0), _point(200.0)),
    )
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
    assert (
        _point(100.0, harmonics_dbfs={2: -50.0}, rew_harmonics_pct={2: 0.3}).has_harmonics is True
    )
