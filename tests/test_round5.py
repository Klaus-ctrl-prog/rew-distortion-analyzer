"""Mini-Korrektur Runde 5: N15 bis N19.

N15: Bericht nennt die Auslöseschwelle 2·B(T) und das Diagnoseband.
N16: Vergleichsbericht nennt beide individuellen Schwellen.
N17: Nicht darstellbarer eigener Rauschwert wird gekennzeichnet und weggelassen, die Kurve bleibt.
N18: Der unerreichbare Zweig THD_DBFS_NOT_COMPUTABLE ist vollständig entfernt.
N19: NaN-Metadaten aus dem Parser werden automatisch als Platzhalter gekennzeichnet (mit echten
     Distortion-Daten aus tests/fixtures; die Summary liegt nicht in Git und ist synthetisch).

Dateien unter tests/fixtures/ werden nur gelesen.
"""

import json
import re
from pathlib import Path

import pytest
from rew_distortion.analysis import analyze_curve, analyze_point
from rew_distortion.compare import compare_curves
from rew_distortion.models import DistortionPoint, MeasurementRef, UserInput
from rew_distortion.parsers.distortion import combine_units, parse_distortion
from rew_distortion.parsers.measurements import parse_summary
from rew_distortion.provenance import RawResponse
from rew_distortion.report import comparison_report, curve_report
from rew_distortion.validation import consistency
from rew_distortion import analysis as analysis_module
from rew_distortion.validation.consistency import (
    REW_THD_INCONSISTENT,
    amplitude,
    check_thd,
    hn_pct,
    noise_pct,
)

from synthetic import SYNTH_UUID, make_source, summary_bytes

TS = "2026-11-27T09:00:00+00:00"
GIT = Path(__file__).parent / "fixtures" / "capture_20261127T112555906373Z" / "git_candidates"


def _row(freq, fund=-60.0, noise=-100.0, harm=None, rew_thd=None, rew_noise=None):
    harm = harm or {}
    own = 100 * (sum(amplitude(h, fund) ** 2 for h in harm.values()) ** 0.5) if harm else 0.0
    return DistortionPoint(
        freq_hz=freq, fund_dbfs=fund, noise_dbfs=noise,
        rew_thd_pct=own if rew_thd is None else rew_thd,
        rew_noise_pct=noise_pct(noise, fund) if rew_noise is None else rew_noise,
        rew_thd_dbfs_raw=0.0,
        harmonics_dbfs=harm,
        rew_harmonics_pct={n: hn_pct(h, fund) for n, h in harm.items()},
    )


def _curve(uuid, title, points, threshold=20.0, **src):
    return analyze_curve(MeasurementRef(uuid, title), make_source(**src), tuple(points),
                         UserInput(spl_calibration_confirmed=True), noise_threshold_db=threshold)


# --- N15: Auslöseschwelle 2·B(T) und Diagnoseband ---

def test_report_states_inconsistent_threshold_two_b():
    p = _row(1000.0, harm={2: -80.0, 3: -80.0}, rew_thd=None)
    own = check_thd(p).calc
    p = _row(1000.0, harm={2: -80.0, 3: -80.0}, rew_thd=own + 1.0)  # Diff 1.0 > 2·B
    curve = _curve("u1", "t", [p])
    entry = curve_report(curve)["points"][0]
    tc = entry["thd_check"]
    assert tc["inconsistent_when_abs_diff_above"] == pytest.approx(2 * tc["bound_B"])
    assert tc["diagnostic_band"] == pytest.approx([tc["bound_B"], 2 * tc["bound_B"]])
    assert REW_THD_INCONSISTENT in entry["flags"]
    assert abs(tc["diff"]) > tc["inconsistent_when_abs_diff_above"]


def test_flag_threshold_matches_report_threshold_on_boundary():
    """Knapp unterhalb 2·B kein Flag; knapp oberhalb Flag. Der Bericht nennt exakt diese Grenze."""
    base = _row(1000.0, harm={2: -80.0, 3: -80.0})
    own = check_thd(base).calc
    bound = check_thd(_row(1000.0, harm={2: -80.0, 3: -80.0}, rew_thd=own)).bound
    below = _row(1000.0, harm={2: -80.0, 3: -80.0}, rew_thd=own + 1.9 * bound)
    above = _row(1000.0, harm={2: -80.0, 3: -80.0}, rew_thd=own + 2.1 * bound)
    assert REW_THD_INCONSISTENT not in analyze_point(below, 20.0).quality_flags
    assert REW_THD_INCONSISTENT in analyze_point(above, 20.0).quality_flags


# --- N16: beide Schwellen im Vergleich ---

def test_comparison_reports_both_thresholds_when_they_differ():
    a = _curve("u1", "a", [_row(100.0, noise=-45.0)], threshold=20.0)
    b = _curve("u2", "b", [_row(100.0, noise=-45.0)], threshold=15.0)
    rep = comparison_report(compare_curves(a, b))
    assert rep["first_noise_threshold_db"] == 20.0
    assert rep["second_noise_threshold_db"] == 15.0
    pt = rep["points"][0]
    assert pt["first"]["noise_limited"]["threshold_db"] == 20.0
    assert pt["second"]["noise_limited"]["threshold_db"] == 15.0


def test_comparison_reports_both_thresholds_when_equal():
    a = _curve("u1", "a", [_row(100.0)], threshold=20.0)
    b = _curve("u2", "b", [_row(100.0)], threshold=20.0)
    rep = comparison_report(compare_curves(a, b))
    assert rep["first_noise_threshold_db"] == rep["second_noise_threshold_db"] == 20.0


# --- N17: nicht darstellbarer eigener Rauschwert ---

def test_unrepresentable_own_noise_is_marked_and_omitted_not_aborting():
    # REW-Prozentwert als Testdaten vorgegeben: 10^(-349.5) läge unter dem Darstellbarkeitsbereich.
    p = _row(1000.0, fund=-10.0, noise=-7000.0, rew_noise=0.0)
    curve = _curve("u1", "t", [p])               # Analyse nimmt die Zeile an
    rep = curve_report(curve)                    # Bericht bricht nicht ab
    entry = rep["points"][0]
    assert entry["own_noise_pct"] is None
    assert entry["own_noise_pct_status"] == "nicht darstellbar"
    assert entry["rew_noise_pct"] == p.rew_noise_pct
    assert rep["n_points"] == 1
    json.dumps(rep)


def test_representable_own_noise_is_reported_with_status_ok():
    rep = curve_report(_curve("u1", "t", [_row(1000.0)]))
    entry = rep["points"][0]
    assert entry["own_noise_pct_status"] == "ok" and entry["own_noise_pct"] is not None


# --- N18: unerreichbarer Diagnosezweig ist entfernt ---

def test_thd_dbfs_not_computable_is_removed_everywhere():
    assert not hasattr(consistency, "THD_DBFS_NOT_COMPUTABLE")
    assert not hasattr(consistency, "thd_dbfs_computable")
    assert not hasattr(analysis_module, "THD_DBFS_NOT_COMPUTABLE")
    assert not hasattr(analysis_module, "thd_dbfs_computable")


def test_no_diagnostic_code_is_emitted_for_extreme_pair():
    """Keine Ersatzdiagnose: Ein nicht darstellbarer Wert wird mit INVALID_VALUE abgelehnt (N2)."""
    from rew_distortion.exceptions import InvalidValueError
    p = DistortionPoint(freq_hz=1000.0, fund_dbfs=-1e308, noise_dbfs=-1e308, rew_thd_pct=0.0,
                        rew_noise_pct=0.0, rew_thd_dbfs_raw=0.0,
                        harmonics_dbfs={2: 1e308}, rew_harmonics_pct={2: 0.0})
    with pytest.raises(InvalidValueError):
        analyze_point(p, 20.0)


# --- N19: NaN-Metadaten werden automatisch Platzhalter ---

def _raw_list(path, body, placeholder=False):
    return RawResponse.from_bytes(path, 200, TS, body, placeholder=placeholder)


def test_nan_optional_metadata_is_marked_as_placeholder_by_parser():
    summary = (
        summary_bytes()
        .replace(b'"splOffsetdB": 120.0', b'"splOffsetdB": NaN')
        .replace(
            b'"soundcardCalPath": "No cal file"',
            b'"soundcardCalPath": "No cal file", "signalToNoisedB": NaN',
        )
    )
    ref, src = parse_summary(
        RawResponse.from_bytes(f"/measurements/{SYNTH_UUID}", 200, TS, summary),
        raw_version=_raw_list("/version", b"{}"),
        raw_measurement_list=_raw_list("/measurements", b"{}"),
        raw_distortion_dbfs=_raw_list(
            f"/measurements/{SYNTH_UUID}/distortion?unit=dBFS&ppo=3", b"{}"
        ),
        raw_distortion_pct=_raw_list(
            f"/measurements/{SYNTH_UUID}/distortion?unit=percent&ppo=3", b"{}"
        ),
        api_version="0.9.8",
        ppo=3,
    )
    assert set(src.placeholder_fields) == {"spl_offset_db", "signal_to_noise_db"}


def test_regular_metadata_is_not_marked_as_placeholder():
    _, src = parse_summary(
        RawResponse.from_bytes(f"/measurements/{SYNTH_UUID}", 200, TS, summary_bytes()),
        raw_version=_raw_list("/version", b"{}"),
        raw_measurement_list=_raw_list("/measurements", b"{}"),
        raw_distortion_dbfs=_raw_list(
            f"/measurements/{SYNTH_UUID}/distortion?unit=dBFS&ppo=3", b"{}"
        ),
        raw_distortion_pct=_raw_list(
            f"/measurements/{SYNTH_UUID}/distortion?unit=percent&ppo=3", b"{}"
        ),
        api_version="0.9.8",
        ppo=3,
    )
    assert src.placeholder_fields == ()


@pytest.mark.skipif(not GIT.exists(), reason="Git-Fixtures nicht vorhanden")
def test_nan_metadata_marked_in_report_with_real_distortion_fixture():
    """Echte Distortion-Antworten aus tests/fixtures; die Summary ist synthetisch (nicht in Git)."""
    name = sorted(GIT.glob("*_distortion_dBFS.body"))[0]
    uuid = re.match(r"^\d\d_([0-9a-f-]{36})_", name.name).group(1)
    meta = json.loads(name.with_suffix(".meta.json").read_text(encoding="utf-8"))
    pct_path = GIT / name.name.replace("dBFS", "percent")
    pct_meta = json.loads(pct_path.with_suffix(".meta.json").read_text(encoding="utf-8"))
    dbfs_raw = RawResponse.from_bytes(meta["request_path"], 200, TS, name.read_bytes())
    pct_raw = RawResponse.from_bytes(pct_meta["request_path"], 200, TS, pct_path.read_bytes())
    summary = (
        f'{{"uuid": "{uuid}", "title": "fixture", "rewVersion": "unbekannt", "sampleRate": '
        '48000.0, '
        f'"startFreq": 20.0, "endFreq": 16000.0, "date": "unbekannt", '
        f'"splOffsetdB": NaN, "micCalPath": "No cal file", "signalToNoisedB": NaN}}'
    ).encode()
    ppo = int(re.search(r"ppo=(\d+)", meta["request_path"]).group(1))
    ref, src = parse_summary(
        RawResponse.from_bytes(f"/measurements/{uuid}", 200, TS, summary),
        raw_version=RawResponse.from_bytes(
            "/version", 200, TS, (GIT / "00_version.body").read_bytes()
        ),
        raw_measurement_list=_raw_list("/measurements", b"{}", placeholder=True),
        raw_distortion_dbfs=dbfs_raw,
        raw_distortion_pct=pct_raw,
        api_version="5.40 Beta 135 API 0.9.8",
        ppo=ppo,
    )
    points = combine_units(
        parse_distortion(name.read_bytes(), "dBFS"),
        parse_distortion(pct_path.read_bytes(), "percent"),
    )
    curve = analyze_curve(
        ref, src, points, UserInput(spl_calibration_confirmed=False), noise_threshold_db=20.0
    )
    rep = curve_report(curve)
    assert set(rep["metadata_placeholders"]) == {"spl_offset_db", "signal_to_noise_db"}
    assert rep["spl_output"] == "unterdrückt"
    assert rep["provenance"]["raw_measurement_list"]["placeholder"] is True
    assert rep["provenance"]["raw_distortion_dbfs"]["placeholder"] is False
    json.dumps(rep)
