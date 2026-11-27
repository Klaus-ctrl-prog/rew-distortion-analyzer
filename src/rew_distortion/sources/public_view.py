"""Whitelist-Ausgabe einer Messung (Architektur §6, FESTLEGUNG Stufe 2a).

Nur ausdrücklich genannte Felder werden übernommen. Kalibrierpfade (``micCalPath``,
``soundcardCalPath``, ``containingFilePath``), Rohbytes, Hashes und Provenienz-Objekte sind nie Teil
der Ausgabe.
"""

from __future__ import annotations

from ..models import DistortionCurve


def public_view(curve: DistortionCurve) -> dict:
    src = curve.source
    return {
        "uuid": curve.ref.uuid,
        "title": curve.ref.title,
        "rew_version": src.rew_version,
        "date": src.date,
        "sample_rate": src.sample_rate,
        "start_freq": src.start_freq,
        "end_freq": src.end_freq,
        "ppo": src.ppo,
        "points": [
            {
                "freq_hz": p.freq_hz,
                "fund_dbfs": p.fund_dbfs,
                "noise_dbfs": p.noise_dbfs,
                "rew_thd_pct": p.rew_thd_pct,
                "rew_noise_pct": p.rew_noise_pct,
                "rew_thd_dbfs_raw": p.rew_thd_dbfs_raw,
                "harmonics_dbfs": dict(p.harmonics_dbfs),
                "rew_harmonics_pct": dict(p.rew_harmonics_pct),
            }
            for p in curve.points
        ],
    }
