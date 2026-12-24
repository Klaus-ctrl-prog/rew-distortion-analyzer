"""Robustheit gegen übergroße und extreme Werte (N1, N2) und Strukturfälle (N4).

Alle Eingaben sind synthetisch. Erwartet wird jeweils eine Spezifikations-Exception
(INVALID_VALUE bzw. INVALID_DATA_LAYOUT). Kein unbehandelter ValueError, OverflowError oder
log10(0)-Fehler darf entstehen. Es wird keine Plausibilitätsgrenze festgelegt (§9 Nr. 16 OFFEN).
"""

from typing import Any
import pytest
from rew_distortion.analysis import analyze_point
from rew_distortion.exceptions import (
    InvalidDataLayoutError,
    InvalidValueError,
    UnsupportedTypeError,
)
from rew_distortion.models import DistortionPoint
from rew_distortion.numeric import is_finite_number
from rew_distortion.parsers import optional_number
from rew_distortion.parsers.distortion import TYPE, parse_distortion
from rew_distortion.parsers.measurements import parse_summary
from rew_distortion.report import curve_report
from rew_distortion.validation.consistency import thd_db
from rew_distortion.validation.tolerance import rew_percent_quantum

from synthetic import distortion_bytes, raw, summary_bytes, SYNTH_UUID
import json

HUGE = 10 ** 400  # übergroße Ganzzahl, als Gleitkommazahl nicht darstellbar


# --- N1: übergroße Ganzzahlen ---

def test_is_finite_number_rejects_oversized_int():
    assert is_finite_number(HUGE) is False
    assert is_finite_number(1) is True


def test_oversized_int_cell_is_invalid_value():
    with pytest.raises(InvalidValueError):
        parse_distortion(distortion_bytes([[1000, -60, HUGE, -90]]), "dBFS")


def test_oversized_int_required_summary_field_is_invalid_value():
    raw_bytes = summary_bytes().replace(b'"sampleRate": 48000.0', b'"sampleRate": ' + b"9" * 400)
    refs = dict(
        raw_version=raw("/version", b"{}"),
        raw_measurement_list=raw("/measurements", b"{}"),
        raw_distortion_dbfs=raw(f"/measurements/{SYNTH_UUID}/distortion?unit=dBFS&ppo=3", b"{}"),
        raw_distortion_pct=raw(f"/measurements/{SYNTH_UUID}/distortion?unit=percent&ppo=3", b"{}"),
        api_version="0.9.8",
        ppo=3,
    )
    with pytest.raises(InvalidValueError):
        parse_summary(raw(f"/measurements/{SYNTH_UUID}", raw_bytes), **refs)


def test_oversized_optional_offset_becomes_no_calibration_material():
    """Übergroßer optionaler Wert ist „nicht endlich“ (§6 NO_CALIBRATION), kein Importabbruch."""
    value = optional_number({"splOffsetdB": HUGE}, "splOffsetdB")
    assert value is not None and not is_finite_number(value)


# --- N2: extreme dBFS-Werte ---


def _extreme_point(**kw) -> DistortionPoint:
    base: dict[str, Any] = dict(
        freq_hz=1000.0,
        fund_dbfs=0.0,
        noise_dbfs=-100.0,
        rew_thd_pct=1.0,
        rew_noise_pct=0.1,
        rew_thd_dbfs_raw=-40.0,
        harmonics_dbfs={2: -50.0},
        rew_harmonics_pct={2: 0.3},
    )
    base.update(kw)
    return DistortionPoint(**base)


def test_underflow_harmonic_is_invalid_value_not_zero():
    """Hn = −7000 dBFS gegen 0 dBFS: a_n underläuft auf 0. Kein THD = 0, kein log(0)."""
    p = _extreme_point(harmonics_dbfs={2: -7000.0}, rew_harmonics_pct={2: 0.0})
    with pytest.raises(InvalidValueError):
        analyze_point(p, 20.0)


def test_overflow_harmonic_is_invalid_value():
    p = _extreme_point(harmonics_dbfs={2: 6200.0}, rew_harmonics_pct={2: 1.0})
    with pytest.raises(InvalidValueError):
        analyze_point(p, 20.0)


def test_overflow_in_dbfs_thd_diagnostic_is_invalid_value():
    p = _extreme_point(harmonics_dbfs={2: 3300.0}, rew_harmonics_pct={2: 1.0})
    with pytest.raises(InvalidValueError):
        analyze_point(p, 20.0)


def test_thd_db_of_zero_is_invalid_value_not_value_error():
    with pytest.raises(InvalidValueError):
        thd_db(0.0)


def test_quantum_rejects_non_finite_percent():
    with pytest.raises(InvalidValueError):
        rew_percent_quantum(HUGE)


def test_ordinary_extreme_but_representable_values_pass():
    p = analyze_point(_extreme_point(harmonics_dbfs={2: -300.0}, rew_harmonics_pct={2: 0.0}), 20.0)
    assert p.thd_pct is not None and p.thd_pct > 0


def test_report_on_representable_curve_has_no_exception():
    from synthetic import make_source
    from rew_distortion.models import MeasurementRef, UserInput
    from rew_distortion.analysis import analyze_curve
    curve = analyze_curve(MeasurementRef("u", "t"), make_source(), (_extreme_point(),),
                          UserInput(spl_calibration_confirmed=True), 20.0)
    json.dumps(curve_report(curve))


# --- N4: Strukturfälle ---

def test_missing_type_is_layout_error_not_unsupported():
    """FESTLEGUNG N4: fehlender Schlüssel type ist ein Strukturfehler; vorhandener falscher Typ
    ist UNSUPPORTED_TYPE.
    """
    raw_bytes = b'{"columnHeaders": [], "data": []}'
    with pytest.raises(InvalidDataLayoutError):
        parse_distortion(raw_bytes, "dBFS")


def test_wrong_type_value_is_unsupported_type():
    with pytest.raises(UnsupportedTypeError):
        parse_distortion(
            distortion_bytes([[1000.0, -60.0, -70.0, -90.0]], type_="IMD vs level"), "dBFS"
        )


def test_non_object_document_is_layout_error():
    with pytest.raises(InvalidDataLayoutError):
        parse_distortion(b"[1, 2, 3]", "dBFS")


def test_correct_type_still_parses():
    assert TYPE == "THD vs frequency with stimulus sine sweep"
    assert (
        len(parse_distortion(distortion_bytes([[1000.0, -60.0, -70.0, -90.0]]), "dBFS").rows) == 1
    )
