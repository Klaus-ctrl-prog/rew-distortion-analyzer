"""Bericht (Spezifikation 1.3, §6.1, §7).

Jede Zahl erscheint mit ihrem Qualitätsstatus, mit Provenienz (Bytes-Hashes), mit dem REW-Wert,
gegen den geprüft wurde, und mit der Schwelle eines Hinweises (N10). Kalibrierpfade und Rohbytes
erscheinen nicht. Platzhalter sind markiert (Runde 3, N19).

N15: Für REW_THD_INCONSISTENT wird die tatsächliche Auslösegrenze 2·B(T) ausgegeben, für die
Diagnose das Band B(T) < |Diff| <= 2·B(T). Der Faktor 2 bleibt OFFEN (§9 Nr. 6).
N16: Im Vergleich werden beide individuellen Schwellen ausgegeben.
N17: Ein eigener Wert, der nicht sicher darstellbar ist, wird als „nicht darstellbar“ gekennzeichnet
und weggelassen. Die Kurve wird dadurch nicht abgebrochen.
"""

from __future__ import annotations

from .analysis import spl_values
from .compare import CurveComparison, PointComparison
from .exceptions import InvalidValueError
from .identity import durable_identity
from .models import DistortionCurve, DistortionPoint
from .quality.rules import NOISE_LIMITED, harmonics_below_noise, noise_limited_share
from .validation.consistency import (
    check_thd,
    hn_pct,
    noise_pct,
    rew_zero_harmonics,
    thd_db,
    thd_dbfs_from_harmonics,
)

_RAW_NAMES = (
    "raw_version",
    "raw_measurement_list",
    "raw_summary",
    "raw_distortion_dbfs",
    "raw_distortion_pct",
)
NOT_REPRESENTABLE = "nicht darstellbar"


def _own(fn, *args) -> tuple[float | None, str]:
    """Eigener Wert, sofern darstellbar; sonst (None, „nicht darstellbar“) (N17)."""
    try:
        return fn(*args), "ok"
    except InvalidValueError:
        return None, NOT_REPRESENTABLE


def point_detail(p: DistortionPoint, threshold: float | None) -> dict:
    """Vollständige Angaben eines Punktes mit den REW-Werten, gegen die geprüft wird (N10, N15,
    N17).
    """
    fund = p.fund_dbfs
    own_noise, own_noise_status = _own(noise_pct, p.noise_dbfs, fund)
    harmonics = {}
    for n, h in sorted(p.harmonics_dbfs.items()):
        own, status = _own(hn_pct, h, fund)
        harmonics[n] = {
            "dbfs": h,
            "rew_pct": p.rew_harmonics_pct[n],
            "own_pct": own,
            "own_pct_status": status,
        }
    c = check_thd(p)
    thd_check = None
    if c is not None:
        thd_check = {
            "own_pct": c.calc,
            "rew_pct": c.rew,
            "diff": c.diff,
            "bound_B": c.bound,
            # N15: tatsächliche Auslöseschwelle von REW_THD_INCONSISTENT und Diagnoseband
            "inconsistent_when_abs_diff_above": 2 * c.bound,
            "diagnostic_band": [c.bound, 2 * c.bound],
        }
    profile = p.profile
    return {
        "freq_hz": p.freq_hz,
        "fund_dbfs": fund,
        "noise_dbfs": p.noise_dbfs,
        "rew_noise_pct": p.rew_noise_pct,
        "own_noise_pct": own_noise,
        "own_noise_pct_status": own_noise_status,
        "rew_thd_pct": p.rew_thd_pct,
        "thd_pct": p.thd_pct,
        "thd_db": thd_db(p.thd_pct) if p.thd_pct is not None else None,
        "thd_harmonic_count": p.thd_harmonic_count,
        "thd_check": thd_check,
        "rew_thd_dbfs_raw": p.rew_thd_dbfs_raw,
        "thd_dbfs_from_harmonics": thd_dbfs_from_harmonics(p) if p.has_harmonics else None,
        "harmonics": harmonics,
        "harmonics_below_noise": list(harmonics_below_noise(p)),
        "rew_zero_harmonics": list(rew_zero_harmonics(p)),
        "noise_limited": {
            "threshold_db": threshold,
            "rule": "noise_dbfs >= fund_dbfs - threshold_db",
            "flagged": NOISE_LIMITED in p.quality_flags,
        },
        "profile_set": sorted(profile.harmonic_set) if profile is not None else [],
        "profile_shares": dict(profile.shares)
        if profile is not None and profile.shares is not None
        else None,
        "even": profile.even if profile is not None else None,
        "odd": profile.odd if profile is not None else None,
        "h2_h3_db": profile.h2_h3_db if profile is not None else None,
        "flags": list(p.quality_flags),
        "diagnostics": list(p.diagnostics),
    }


def curve_report(curve: DistortionCurve) -> dict:
    """Berichtsstruktur einer Kurve. Kopfangaben nach §6.1."""
    n_noise, share_noise = noise_limited_share(curve.points)
    spl = spl_values(curve)
    provenance = {}
    for name in _RAW_NAMES:
        raw = getattr(curve.source, name)
        provenance[name] = {
            "request_path": raw.request_path,
            "raw_sha256": raw.raw_sha256,
            "byte_length": raw.byte_length,
            "fetched_at_utc": raw.fetched_at_utc,
            "placeholder": raw.placeholder,
        }
    points = []
    for i, p in enumerate(curve.points):
        entry = point_detail(p, curve.noise_threshold_db)
        if spl is not None:
            entry["spl_db"] = spl[i]
        points.append(entry)
    return {
        "uuid": curve.uuid,
        "identity": durable_identity(curve),
        "title": curve.ref.title,
        "rew_version": curve.source.rew_version,
        "api_version": curve.source.api_version,
        "ppo": curve.source.ppo,
        "measurement_flags": list(curve.quality_flags),
        "noise_threshold_db": curve.noise_threshold_db,
        "metadata_placeholders": list(curve.source.placeholder_fields),
        "n_points": len(curve.points),
        "n_noise_limited": n_noise,
        "share_noise_limited": share_noise,
        "spl_output": "ausgegeben" if spl is not None else "unterdrückt",
        "provenance": provenance,
        "points": points,
    }


def _comparison_point(
    pc: PointComparison, first_threshold: float | None, second_threshold: float | None
) -> dict:
    cmp = pc.profile
    return {
        "freq_hz": pc.freq_hz,
        "first_flags": list(pc.first.quality_flags),
        "second_flags": list(pc.second.quality_flags),
        "first": point_detail(pc.first, first_threshold),
        "second": point_detail(pc.second, second_threshold),
        "thd_pct_first": cmp.thd_pct_first if cmp else None,
        "thd_pct_second": cmp.thd_pct_second if cmp else None,
        "common_set": sorted(cmp.common) if cmp else [],
        "shares_first": dict(cmp.shares_first) if cmp and cmp.shares_first is not None else None,
        "shares_second": dict(cmp.shares_second) if cmp and cmp.shares_second is not None else None,
        "even_first": cmp.even_first if cmp else None,
        "even_second": cmp.even_second if cmp else None,
        "odd_first": cmp.odd_first if cmp else None,
        "odd_second": cmp.odd_second if cmp else None,
        "h2_h3_db_first": cmp.h2_h3_db_first if cmp else None,
        "h2_h3_db_second": cmp.h2_h3_db_second if cmp else None,
        "flags": list(cmp.flags) if cmp else [],
    }


def comparison_report(comparison: CurveComparison) -> dict:
    """Berichtsstruktur eines Vergleichs (§6.1). Beide Schwellen werden ausgegeben (N16)."""
    first_t = comparison.first_noise_threshold_db
    second_t = comparison.second_noise_threshold_db
    return {
        "first_uuid": comparison.first_uuid,
        "second_uuid": comparison.second_uuid,
        "flags": list(comparison.flags),
        "first_noise_threshold_db": first_t,
        "second_noise_threshold_db": second_t,
        "n_common_freqs": len(comparison.common_freqs),
        "n_noise_limited": comparison.n_noise_limited,
        "share_noise_limited": comparison.share_noise_limited,
        "points": [_comparison_point(pc, first_t, second_t) for pc in comparison.points],
    }
