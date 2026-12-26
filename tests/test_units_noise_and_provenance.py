"""Guard against crossed units, a lost noise boundary and incomplete provenance."""

import hashlib

import pytest

from rew_distortion.parsers.distortion import DistortionTable, combine_units
from rew_distortion.provenance import RawResponse
from rew_distortion.quality.rules import harmonics_below_noise


def test_matching_rows_do_not_allow_reversed_units():
    pct = DistortionTable("percent", ((20.0, -6.0, 1.0, 0.01, 0.9),))
    dbfs = DistortionTable("dBFS", ((20.0, -6.0, -46.0, -86.0, -46.0),))
    with pytest.raises(ValueError, match="dBFS"):
        combine_units(pct, dbfs)


def test_harmonic_at_noise_floor_is_flagged_but_louder_one_is_not():
    dbfs = DistortionTable("dBFS", ((20.0, -6.0, -76.0, -80.0, -80.0, -79.0),))
    pct = DistortionTable("percent", ((20.0, -6.0, 0.03, 0.02, 0.02, 0.022),))
    point, = combine_units(dbfs, pct)
    assert harmonics_below_noise(point) == (2,)


def test_byte_integrity_does_not_replace_request_path():
    payload = b"{}"
    with pytest.raises(ValueError, match="request_path"):
        RawResponse(
            "", 200, "2026-12-26T00:00:00Z", len(payload),
            hashlib.sha256(payload).hexdigest(), payload,
        )
