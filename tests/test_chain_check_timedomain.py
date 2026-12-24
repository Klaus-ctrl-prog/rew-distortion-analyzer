"""Stufe 4: unabhängige Prüfung der Messketten-Prüfung (Review 30.11.2026, Befund 9).

Kein Rückgriff auf die Hypothesenformeln des Codes: Sinus → Polynom (Nichtlinearität) und
IIR-Peaking-Filter (Übertragungsweg) im Zeitbereich, Pegel per DFT (kohärente Perioden).
- Lautsprecherfall: x → Polynom → Filter (Harmonische laufen über den Übertragungsweg).
- Mikrofonfall:     x → Filter → Polynom (Harmonische entstehen erst am Mikrofon).
Dazu von Hand nachgerechnete Literalfälle.
"""

import cmath
import math

from rew_distortion.analysis import analyze_curve
from rew_distortion.chain_check import (
    INCONCLUSIVE,
    MIC_DISTORTION_DOMINANT,
    NO_HARMONIC,
    OUTSIDE_RANGE,
    SPEAKER,
    distance_test,
    summarize,
)
from rew_distortion.models import DistortionPoint, MeasurementRef, UserInput

from synthetic import make_source

FS = 8000
N = 8000  # 1-Hz-Raster, ganzzahlige Frequenzen kohärent
SETTLE = 2000
# Fundamentale mit 2·f und teils 3·f auf dem Raster; 3·f < Nyquist für f ≤ 1250 Hz.
GRID = [
    125.0,
    160.0,
    200.0,
    250.0,
    320.0,
    400.0,
    500.0,
    640.0,
    800.0,
    1000.0,
    1250.0,
    1600.0,
    2000.0,
    2500.0,
    3200.0,
]
FUND_GRID = [f for f in GRID if 3 * f < FS / 2]
AMP = 0.5


def _peaking(f0, gain_db, q):
    a = 10 ** (gain_db / 40)
    w0 = 2 * math.pi * f0 / FS
    alpha = math.sin(w0) / (2 * q)
    b = [1 + alpha * a, -2 * math.cos(w0), 1 - alpha * a]
    den = [1 + alpha / a, -2 * math.cos(w0), 1 - alpha / a]
    return [x / den[0] for x in b], [x / den[0] for x in den]


def _filter(x, coeffs, gain_db):
    (b0, b1, b2), (_a0, a1, a2) = coeffs
    g = 10 ** (gain_db / 20)
    y, x1, x2, y1, y2 = [], 0.0, 0.0, 0.0, 0.0
    for v in x:
        out = b0 * v + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, v, y1, out
        y.append(g * out)
    return y


def _poly(x, a2, a3):
    return [v + a2 * v * v + a3 * v * v * v for v in x]


def _level_db(sig, freq):
    seg = sig[SETTLE:SETTLE + N]
    acc = sum(v * cmath.exp(-2j * math.pi * freq * k / FS) for k, v in enumerate(seg))
    return 20 * math.log10(max(abs(acc) * 2 / N, 1e-30))


def _simulate(case, coeffs, gain_db, a2, a3):
    pts = []
    for f in GRID:
        x = [AMP * math.sin(2 * math.pi * f * k / FS) for k in range(SETTLE + N)]
        if case == "speaker":
            y = _filter(_poly(x, a2, a3), coeffs, gain_db)
        else:
            y = _poly(_filter(x, coeffs, gain_db), a2, a3)
        fund = _level_db(y, f)
        harm = {}
        if f in FUND_GRID:
            harm = {2: _level_db(y, 2 * f), 3: _level_db(y, 3 * f)}
        pts.append(DistortionPoint(
            freq_hz=f, fund_dbfs=fund, noise_dbfs=-200.0, rew_thd_pct=1.0, rew_noise_pct=0.0,
            rew_thd_dbfs_raw=0.0, harmonics_dbfs=harm, rew_harmonics_pct={n: 1.0 for n in harm}))
    return analyze_curve(MeasurementRef(case, "td"), make_source(), tuple(pts), UserInput(), 20.0)


# Fern: Raumüberhöhung bei 700 Hz; nah: andere Raumform bei 900 Hz und +6 dB Pegel.
FAR = (_peaking(700.0, 8.0, 2.0), 0.0)
NEAR = (_peaking(900.0, -6.0, 3.0), 6.0)


def _pair(case, a2=0.02, a3=0.01):
    return _simulate(case, *NEAR, a2, a3), _simulate(case, *FAR, a2, a3)


def test_time_domain_speaker_distortion_is_speaker():
    near, far = _pair("speaker")
    res = distance_test(near, far, band_hz=(125.0, 3200.0))
    s = summarize(res)
    assert s["overall"] == SPEAKER
    assert s["n_mic"] == 0


def test_time_domain_mic_distortion_is_mic():
    near, far = _pair("mic")
    res = distance_test(near, far, band_hz=(125.0, 3200.0))
    s = summarize(res)
    assert s["overall"] == MIC_DISTORTION_DOMINANT
    assert s["n_speaker"] == 0


def _lit(f_rows, harm=None):
    pts = []
    for f, fund in f_rows:
        h = (harm or {}).get(f, {})
        pts.append(DistortionPoint(freq_hz=f, fund_dbfs=fund, noise_dbfs=-150.0, rew_thd_pct=1.0,
                                   rew_noise_pct=0.0, rew_thd_dbfs_raw=0.0, harmonics_dbfs=h,
                                   rew_harmonics_pct={n: 1.0 for n in h}))
    return analyze_curve(MeasurementRef("x", "lit"), make_source(), tuple(pts), UserInput(), 20.0)


def test_literal_hand_calculation():
    far = _lit([(200.0, -20.0), (400.0, -20.0)], {200.0: {2: -60.0}})
    near_spk = _lit([(200.0, -14.0), (400.0, -14.0)], {200.0: {2: -54.0}})
    near_mic = _lit([(200.0, -14.0), (400.0, -14.0)], {200.0: {2: -48.0}})
    (r_spk,) = [r for r in distance_test(near_spk, far, harmonics=(2,)) if r.freq_hz == 200.0]
    (r_mic,) = [r for r in distance_test(near_mic, far, harmonics=(2,)) if r.freq_hz == 200.0]
    assert (r_spk.delta_rel_db, r_spk.predicted_speaker_db, r_spk.predicted_mic_db) == (
        0.0,
        0.0,
        6.0,
    )
    assert r_spk.verdict == SPEAKER and not r_spk.interpolated
    assert r_mic.delta_rel_db == 6.0 and r_mic.verdict == MIC_DISTORTION_DOMINANT


def test_missing_harmonic_is_no_harmonic_not_noise():
    far = _lit([(200.0, -20.0), (400.0, -20.0)], {200.0: {2: -60.0}})
    near = _lit([(200.0, -14.0), (400.0, -14.0)])
    (r,) = [r for r in distance_test(near, far, harmonics=(2,)) if r.freq_hz == 200.0]
    assert r.verdict == NO_HARMONIC


def test_harmonic_outside_band_is_outside_range():
    far = _lit([(200.0, -20.0), (400.0, -20.0)], {200.0: {2: -60.0}})
    near = _lit([(200.0, -14.0), (400.0, -14.0)], {200.0: {2: -54.0}})
    (r,) = distance_test(near, far, harmonics=(2,), band_hz=(100.0, 300.0))
    assert r.freq_hz == 200.0 and r.verdict == OUTSIDE_RANGE


def test_interpolated_points_do_not_decide_overall():
    """Befund 2: H3 bei 3·f liegt nicht auf dem Raster -> zählt nicht fürs Gesamturteil."""
    rows = [(f, -20.0) for f in (200.0, 400.0, 800.0)]
    far = _lit(rows, {200.0: {2: -60.0, 3: -70.0}})
    near = _lit([(f, -14.0) for f in (200.0, 400.0, 800.0)], {200.0: {2: -54.0, 3: -52.0}})
    res = distance_test(near, far)
    h3 = [r for r in res if r.harmonic == 3 and r.freq_hz == 200.0]
    assert h3 and all(r.interpolated for r in h3)
    s = summarize(res)
    assert (
        s["n_mic"] == 0 and s["overall"] == INCONCLUSIVE
    )  # nur 1 gewerteter Punkt (< MIN_VERDICT_POINTS)


def test_single_mic_point_does_not_decide_overall():
    """Befund 3: ein einzelner MIC-Punkt unter vielen SPEAKER-Punkten kippt das Urteil nicht."""
    freqs = [100.0 * 2**k for k in range(7)]
    far = _lit([(f, -20.0) for f in freqs], {f: {2: -60.0} for f in freqs[:6]})
    near_h = {f: {2: -54.0} for f in freqs[:6]}
    near_h[freqs[0]] = {2: -48.0}
    near = _lit([(f, -14.0) for f in freqs], near_h)
    s = summarize(distance_test(near, far, harmonics=(2,)))
    assert s["n_mic"] == 1 and s["overall"] == SPEAKER
