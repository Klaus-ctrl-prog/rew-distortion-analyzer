"""Synthetische Eingaben für die Tests. Keine echten Messdaten, keine lokalen Pfade."""

from __future__ import annotations

import json

from rew_distortion.models import SourceInfo
from rew_distortion.parsers.distortion import HEADERS, TYPE
from rew_distortion.provenance import RawResponse

SYNTH_UUID = "00000000-0000-4000-8000-000000000001"
TS = "2026-11-27T09:00:00+00:00"


def raw(path: str, body: bytes) -> RawResponse:
    return RawResponse.from_bytes(path, 200, TS, body)


def distortion_bytes(
    rows, unit: str = "dBFS", *, type_: str = TYPE, headers=None, measurement: str = "synthetisch"
) -> bytes:
    doc = {
        "measurement": measurement,
        "type": type_,
        "columnHeaders": list(HEADERS[unit] if headers is None else headers),
        "data": rows,
    }
    return json.dumps(doc).encode("utf-8")


def summary_bytes(**overrides) -> bytes:
    doc = {
        "uuid": SYNTH_UUID,
        "title": "synthetisch",
        "rewVersion": "V5.40 beta 115",
        "sampleRate": 48000.0,
        "startFreq": 10.0,
        "endFreq": 20000.0,
        "date": "2026-Jan-01 00:00:00",
        "splOffsetdB": 120.0,
        "micCalPath": "SYNTH-CAL.txt",
        "soundcardCalPath": "No cal file",
        "containingFilePath": "SYNTH-PRIVATE-PATH.mdat",
    }
    for k, v in overrides.items():
        if v is None:
            doc.pop(k, None)
        else:
            doc[k] = v
    return json.dumps(doc).encode("utf-8")


def make_source(*, ppo: int = 3, rew_version: str = "V5.40 beta 115", spl_offset_db=120.0,
                mic_cal_path="SYNTH-CAL.txt", title_uuid: str = SYNTH_UUID) -> SourceInfo:
    """SourceInfo mit synthetischen Rohantworten."""
    return SourceInfo(
        raw_version=raw("/version", b'{"message": "5.40 Beta 135 API 0.9.8"}'),
        raw_measurement_list=raw("/measurements", b'{"1": {}}'),
        raw_summary=raw(f"/measurements/{title_uuid}", summary_bytes()),
        raw_distortion_dbfs=raw(
            f"/measurements/{title_uuid}/distortion?unit=dBFS&ppo={ppo}", b"{}"
        ),
        raw_distortion_pct=raw(
            f"/measurements/{title_uuid}/distortion?unit=percent&ppo={ppo}", b"{}"
        ),
        api_version="0.9.8",
        rew_version=rew_version,
        sample_rate=48000.0,
        start_freq=10.0,
        end_freq=20000.0,
        date="2026-Jan-01",
        ppo=ppo,
        mic_cal_path=mic_cal_path,
        soundcard_cal_path="No cal file",
        spl_offset_db=spl_offset_db,
        signal_to_noise_db=None,
    )
