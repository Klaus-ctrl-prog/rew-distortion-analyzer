"""Parser für /measurements und Summary (Spezifikation 1.3, §2, §3).

Ausschließlich synthetische JSON-Daten im Testcode.
"""

from typing import Any
import json

import pytest
from rew_distortion.exceptions import InvalidDataLayoutError, InvalidValueError
from rew_distortion.models import MeasurementRef
from rew_distortion.parsers.measurements import parse_measurement_list, parse_summary

from synthetic import SYNTH_UUID, raw, summary_bytes

U1 = "11111111-1111-4111-8111-111111111111"
U2 = "22222222-2222-4222-8222-222222222222"


def _refs(summary: bytes, **kw):
    base: dict[str, Any] = dict(
        raw_version=raw("/version", b"{}"),
        raw_measurement_list=raw("/measurements", b"{}"),
        raw_distortion_dbfs=raw(f"/measurements/{SYNTH_UUID}/distortion?unit=dBFS&ppo=3", b"{}"),
        raw_distortion_pct=raw(f"/measurements/{SYNTH_UUID}/distortion?unit=percent&ppo=3", b"{}"),
        api_version="0.9.8",
        ppo=3,
    )
    base.update(kw)
    return parse_summary(raw(f"/measurements/{SYNTH_UUID}", summary), **base)


def _list(entries: dict) -> bytes:
    return json.dumps(entries).encode("utf-8")


def _entry(uuid: str, title: str = "t") -> dict:
    return {"uuid": uuid, "title": title, "rewVersion": "V5.40", "containingFileName": "synth.mdat",
            "containingFilePath": "SYNTH-PRIVATE-PFAD"}


def test_list_maps_index_to_uuid_and_title():
    out = parse_measurement_list(_list({"1": _entry(U1, "a"), "2": _entry(U2, "b")}))
    assert out == {"1": MeasurementRef(uuid=U1, title="a"), "2": MeasurementRef(uuid=U2, title="b")}


def test_private_path_field_never_stored():
    out = parse_measurement_list(_list({"1": _entry(U1)}))
    assert "SYNTH-PRIVATE-PFAD" not in repr(out)


def test_duplicate_uuid_rejected():
    with pytest.raises(InvalidDataLayoutError):
        parse_measurement_list(_list({"1": _entry(U1), "2": _entry(U1)}))


@pytest.mark.parametrize("key", ["a", "1.5", ""])
def test_non_index_key_rejected(key):
    with pytest.raises(InvalidDataLayoutError):
        parse_measurement_list(_list({key: _entry(U1)}))


def test_invalid_uuid_format_rejected():
    with pytest.raises(InvalidDataLayoutError):
        parse_measurement_list(_list({"1": _entry("KEINE-UUID")}))


def test_missing_title_rejected():
    e = _entry(U1)
    del e["title"]
    with pytest.raises(InvalidDataLayoutError):
        parse_measurement_list(_list({"1": e}))


def test_summary_builds_source_with_all_five_references():
    ref, src = _refs(summary_bytes())
    assert ref == MeasurementRef(uuid=SYNTH_UUID, title="synthetisch")
    assert src.raw_summary.request_path.endswith(SYNTH_UUID)
    assert src.raw_version is not None and src.raw_distortion_pct is not None
    assert src.rew_version == "V5.40 beta 115"
    assert src.spl_offset_db == 120.0
    assert src.ppo == 3


def test_calibration_and_private_paths_hidden():
    _, src = _refs(summary_bytes())
    assert "SYNTH-CAL.txt" not in repr(src)
    assert "SYNTH-PRIVATE-PATH" not in repr(src)


def test_optional_signal_to_noise_may_be_absent():
    _, src = _refs(summary_bytes(signalToNoisedB=None))
    assert src.signal_to_noise_db is None


def test_nonfinite_optional_offset_is_kept_for_no_calibration():
    """NaN in splOffsetdB bricht den Import nicht ab; NO_CALIBRATION greift danach (§6)."""
    raw_bytes = summary_bytes().replace(b'"splOffsetdB": 120.0', b'"splOffsetdB": NaN')
    _, src = _refs(raw_bytes)
    assert src.spl_offset_db is not None and src.spl_offset_db != src.spl_offset_db  # NaN


def test_wrong_type_optional_field_is_layout_error():
    with pytest.raises(InvalidDataLayoutError):
        _refs(summary_bytes(splOffsetdB="120"))


def test_missing_required_field_is_layout_error():
    with pytest.raises(InvalidDataLayoutError):
        _refs(summary_bytes(sampleRate=None))


def test_nonfinite_required_number_is_invalid_value():
    raw_bytes = summary_bytes().replace(b'"sampleRate": 48000.0', b'"sampleRate": NaN')
    with pytest.raises(InvalidValueError):
        _refs(raw_bytes)
