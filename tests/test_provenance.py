"""RawResponse-Provenienz (Spezifikation 1.3, §3, §8.4) und UTC-Pflicht (Befund 9)."""

import dataclasses
import hashlib

import pytest
from rew_distortion.provenance import RawResponse

TS = "2026-11-27T09:46:07.000+00:00"


def test_hash_is_sha256_over_received_bytes():
    body = b'{"message": "5.40 Beta 135 API 0.9.8"}'
    r = RawResponse.from_bytes("/version", 200, TS, body)
    assert r.raw_sha256 == hashlib.sha256(body).hexdigest()
    assert r.byte_length == len(body)
    assert r.verify() is True


def test_whitespace_change_changes_hash():
    compact = b'{"message":"x"}'
    spaced = b'{\n  "message": "x"\n}'
    assert RawResponse.from_bytes("/version", 200, TS, compact).raw_sha256 != \
        RawResponse.from_bytes("/version", 200, TS, spaced).raw_sha256


def test_modified_bytes_rejected_at_construction():
    """N8: Die Provenienz wird im Konstruktor geprüft, ein Replace mit anderen Bytes scheitert."""
    r = RawResponse.from_bytes("/version", 200, TS, b"abc")
    with pytest.raises(ValueError):
        dataclasses.replace(r, raw_bytes=b"abd")


def test_verify_true_for_consistent_response():
    assert RawResponse.from_bytes("/version", 200, TS, b"abc").verify() is True


def test_direct_constructor_rejects_non_utc_timestamp():
    """N8: Auch der direkte Konstruktor verlangt UTC."""
    body = b"x"
    with pytest.raises(ValueError):
        RawResponse(
            request_path="/version",
            http_status=200,
            fetched_at_utc="2026-11-27T10:00:00+01:00",
            byte_length=1,
            raw_sha256=hashlib.sha256(body).hexdigest(),
            raw_bytes=body,
        )


def test_raw_bytes_hidden_in_repr():
    r = RawResponse.from_bytes("/version", 200, TS, b"SYNTH-GEHEIM")
    assert "SYNTH-GEHEIM" not in repr(r)


@pytest.mark.parametrize("bad_ts", ["27.11.2026", "not-a-date"])
def test_invalid_timestamp_rejected(bad_ts):
    with pytest.raises(ValueError):
        RawResponse.from_bytes("/version", 200, bad_ts, b"x")


@pytest.mark.parametrize("ts", [
    "2026-11-27T09:46:07",               # naiv, ohne Zeitzone
    "2026-11-27T10:46:07+01:00",         # Zeitzone ungleich UTC
    "2026-11-27T09:46:07-00:30",         # Zeitzone ungleich UTC
])
def test_non_utc_timestamp_rejected(ts):
    with pytest.raises(ValueError):
        RawResponse.from_bytes("/version", 200, ts, b"x")


def test_z_suffix_is_utc():
    assert RawResponse.from_bytes(
        "/version", 200, "2026-11-27T09:46:07Z", b"x"
    ).fetched_at_utc.endswith("Z")


def test_bool_status_rejected():
    with pytest.raises(TypeError):
        RawResponse.from_bytes("/version", True, TS, b"x")


def test_non_bytes_rejected():
    with pytest.raises(TypeError):
        RawResponse.from_bytes("/version", 200, TS, "text")  # type: ignore[arg-type]
