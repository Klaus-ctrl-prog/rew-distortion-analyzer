"""Parser für Distortion-Antworten (Spezifikation 1.3, §2.1, §4)."""

import pytest
from rew_distortion.exceptions import (
    InvalidDataLayoutError,
    InvalidValueError,
    UnexpectedHeadersError,
    UnitMismatchError,
    UnsupportedTypeError,
)
from rew_distortion.parsers.distortion import HEADERS, combine_units, parse_distortion

from synthetic import distortion_bytes

ROW_DBFS = [1000.0, -60.0, -70.0, -90.0, -50.0, -55.0]        # f, Fund, THD, Noise, H2, H3
ROW_PCT = [1000.0, 0.1, 0.31, 0.003, 0.32, 0.18]
ROW_NO_H_DBFS = [12500.0, -60.0, 0.0, -115.0]                 # Zeilenlänge 4
ROW_NO_H_PCT = [12500.0, 0.1, 0.0, 0.0]


def test_parses_valid_dbfs_table():
    t = parse_distortion(distortion_bytes([ROW_DBFS]), "dBFS")
    assert t.unit == "dBFS" and len(t.rows) == 1 and t.freqs == (1000.0,)


def test_wrong_type_is_unsupported():
    with pytest.raises(UnsupportedTypeError):
        parse_distortion(distortion_bytes([ROW_DBFS], type_="IMD vs level"), "dBFS")


def test_type_is_checked_before_measurement_and_headers():
    """Regel 1 vor allen übrigen Prüfungen; fehlendes measurement ist kein Fehler (Regel 5)."""
    raw = b'{"type": "IMD vs level", "columnHeaders": [], "data": []}'
    with pytest.raises(UnsupportedTypeError):
        parse_distortion(raw, "dBFS")


def test_missing_measurement_key_is_not_an_error():
    raw = (
        b'{"type": "THD vs frequency with stimulus sine sweep", "columnHeaders": %s, "data": '
        b'[[1000.0, -60.0, -70.0, -90.0]]}'
        % (
            b'["Freq (Hz)", "Fundamental (dBFS)", "THD (dBFS)", "Noise (dBFS)", "H2 (dBFS)", "H3 '
            b'(dBFS)", "H4 (dBFS)", "H5 (dBFS)", "H6 (dBFS)", "H7 (dBFS)", "H8 (dBFS)", "H9 '
            b'(dBFS)"]'
        )
    )
    assert len(parse_distortion(raw, "dBFS").rows) == 1


def test_wrong_headers_are_rejected():
    headers = list(HEADERS["dBFS"])
    headers[1] = "Fundamental (dB)"
    with pytest.raises(UnexpectedHeadersError):
        parse_distortion(distortion_bytes([ROW_DBFS], headers=headers), "dBFS")


def test_missing_headers_are_unexpected():
    raw = (
        b'{"type": "THD vs frequency with stimulus sine sweep", "data": [[1000.0, -60.0, -70.0, '
        b'-90.0]]}'
    )
    with pytest.raises(UnexpectedHeadersError):
        parse_distortion(raw, "dBFS")


def test_percent_headers_rejected_for_dbfs_unit():
    with pytest.raises(UnexpectedHeadersError):
        parse_distortion(distortion_bytes([ROW_PCT], unit="percent"), "dBFS")


def test_flat_array_is_layout_error():
    with pytest.raises(InvalidDataLayoutError):
        parse_distortion(distortion_bytes([1.0, 2.0, 3.0, 4.0]), "dBFS")


@pytest.mark.parametrize("row", [[1000.0, -60.0, -70.0], [1000.0] + [-60.0] * 12])
def test_row_length_outside_4_to_12_is_layout_error(row):
    with pytest.raises(InvalidDataLayoutError):
        parse_distortion(distortion_bytes([row]), "dBFS")


@pytest.mark.parametrize("row", [[0.0, -60.0, -70.0, -90.0], [-5.0, -60.0, -70.0, -90.0]])
def test_nonpositive_frequency_is_invalid_value(row):
    with pytest.raises(InvalidValueError):
        parse_distortion(distortion_bytes([row]), "dBFS")


def test_nan_literal_is_invalid_value():
    raw = distortion_bytes([ROW_DBFS]).replace(b"-60.0", b"NaN", 1)
    with pytest.raises(InvalidValueError):
        parse_distortion(raw, "dBFS")


def test_boolean_cell_is_invalid_value():
    with pytest.raises(InvalidValueError):
        parse_distortion(distortion_bytes([[1000.0, -60.0, True, -90.0]]), "dBFS")


@pytest.mark.parametrize("row", [
    [1000.0, 0.1, -0.31, 0.003],            # THD (%)
    [1000.0, 0.1, 0.31, -0.003],            # Noise (%)
    [1000.0, 0.1, 0.31, 0.003, -0.32],      # H2 (%)
])
def test_negative_percent_values_are_invalid_value(row):
    with pytest.raises(InvalidValueError):
        parse_distortion(distortion_bytes([row], unit="percent"), "percent")


def test_negative_fundamental_db_is_allowed():
    row = [1000.0, -4.5, 0.31, 0.003]
    t = parse_distortion(distortion_bytes([row], unit="percent"), "percent")
    assert t.rows[0][1] == -4.5


def test_negative_dbfs_values_are_allowed():
    assert parse_distortion(distortion_bytes([ROW_DBFS]), "dBFS").rows[0][2] == -70.0


def test_non_increasing_frequencies_are_rejected():
    with pytest.raises(InvalidValueError):
        parse_distortion(
            distortion_bytes([[1000.0, -60.0, -70.0, -90.0], [500.0, -60.0, -70.0, -90.0]]), "dBFS"
        )


def test_duplicate_keys_rejected():
    raw = b'{"measurement": "a", "measurement": "b", "type": "x", "columnHeaders": [], "data": []}'
    with pytest.raises(InvalidDataLayoutError):
        parse_distortion(raw, "dBFS")


def test_combine_maps_harmonics_by_position_without_zero_fill():
    dbfs = parse_distortion(distortion_bytes([ROW_DBFS, ROW_NO_H_DBFS]), "dBFS")
    pct = parse_distortion(distortion_bytes([ROW_PCT, ROW_NO_H_PCT], unit="percent"), "percent")
    p1, p2 = combine_units(dbfs, pct)
    assert p1.harmonics_dbfs == {2: -50.0, 3: -55.0}
    assert p1.rew_harmonics_pct == {2: 0.32, 3: 0.18}
    assert p2.harmonics_dbfs == {} and p2.has_harmonics is False
    assert p1.fund_dbfs == -60.0 and p1.noise_dbfs == -90.0 and p1.rew_thd_dbfs_raw == -70.0


def test_combine_rejects_different_frequencies():
    dbfs = parse_distortion(distortion_bytes([ROW_DBFS]), "dBFS")
    other = [1000.0000000000001, 0.1, 0.31, 0.003, 0.32, 0.18]
    pct = parse_distortion(distortion_bytes([other], unit="percent"), "percent")
    with pytest.raises(UnitMismatchError):
        combine_units(dbfs, pct)


def test_combine_rejects_different_row_lengths():
    dbfs = parse_distortion(distortion_bytes([ROW_DBFS]), "dBFS")
    pct = parse_distortion(distortion_bytes([ROW_NO_H_PCT], unit="percent"), "percent")
    with pytest.raises(UnitMismatchError):
        combine_units(dbfs, pct)


def test_integer_and_float_spelling_of_same_frequency_are_equal():
    dbfs = parse_distortion(distortion_bytes([[1000, -60, -70, -90]]), "dBFS")
    pct = parse_distortion(
        distortion_bytes([[1000.0, 0.1, 0.31, 0.003]], unit="percent"), "percent"
    )
    assert len(combine_units(dbfs, pct)) == 1
