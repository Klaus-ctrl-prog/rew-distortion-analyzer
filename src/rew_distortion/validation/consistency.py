"""Numerik und Konsistenz: Hn, Noise, THD, Harmonischenprofil, SPL (Spezifikation 1.3, §5, §6).

Relative Größen werden ausschließlich aus dBFS-Werten gebildet (§5). Der Vergleich mit
REW-Prozentwerten dient nur der Prüfung.

Darstellbarkeit (N2): Ein eigener Analysewert, der nicht endlich oder nicht positiv darstellbar
ist (Überlauf, Unterlauf auf 0), führt zu INVALID_VALUE. Es wird nichts ersetzt. Es wird keine
Plausibilitätsgrenze für dBFS-Werte festgelegt (§9 Nr. 16 bleibt OFFEN).

Diagnose (N11): Die dBFS-Diagnose wird im Logarithmusbereich berechnet (mathematisch identisch zu
10·log10(Σ 10^(Hn/10))), damit absolute Pegel nicht unterlaufen. Eigene Analysewerte (THD, Hn)
bleiben nach N2 bei Unterlauf oder Überlauf INVALID_VALUE. Es gibt keine Ersatzdiagnose (N18).

OFFEN (§9):
  - Faktor 2 der Laufzeitgrenze REW_THD_INCONSISTENT (hier fest als 2·B(T); Nr. 6).
  - Die Schwelle 1 dB von REW_THD_DBFS_INCONSISTENT ist FESTLEGUNG (§6), nicht hergeleitet.

Diagnoseeinträge (keine Qualitätsregeln, nur ``diagnostics``). Die Bezeichner sind FESTLEGUNGEN
dieser Implementierung. Gekennzeichnet werden Null-Fälle, die §5.1 nicht regelt; bei ihnen wird
nicht gegen B geprüft (Projektleiter-Entscheidung Runde 3):
  - THD_DIAG_BETWEEN_B_AND_2B: B(T) < |THD_eigen − T| <= 2·B(T) (§6: „nur Diagnoseeintrag“).
  - THD_REW_ZERO_WITH_HARMONICS: REW-THD = 0 bei vorhandenen Harmonischen.
  - HN_REW_ZERO: mindestens ein Hn (%) = 0 bei vorhandenen Harmonischen.
  - NOISE_REW_ZERO: Noise (%) = 0, mit oder ohne Harmonische (Entscheidung Runde 3, N13).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..exceptions import InvalidValueError
from ..models import DistortionPoint, HarmonicProfile
from ..numeric import require_finite, require_positive_finite
from .tolerance import tolerance_bound

PROFILE_INCOMPLETE = "PROFILE_INCOMPLETE"
HARMONIC_SET_MISMATCH = "HARMONIC_SET_MISMATCH"
REW_THD_INCONSISTENT = "REW_THD_INCONSISTENT"
REW_THD_DBFS_INCONSISTENT = "REW_THD_DBFS_INCONSISTENT"
THD_DIAG_BETWEEN_B_AND_2B = "THD_DIAG_BETWEEN_B_AND_2B"
THD_REW_ZERO_WITH_HARMONICS = "THD_REW_ZERO_WITH_HARMONICS"
HN_REW_ZERO = "HN_REW_ZERO"
NOISE_REW_ZERO = "NOISE_REW_ZERO"

_SQRT2_DB = 20 * math.log10(math.sqrt(2))  # 3,0103 dB


def amplitude(harm_dbfs: float, fund_dbfs: float) -> float:
    """a_n = 10^((Hn_dbfs − fund_dbfs)/20)  (§5). Überlauf und Unterlauf auf 0 ergeben
    INVALID_VALUE.
    """
    exponent = (require_finite(harm_dbfs, "Hn_dbfs") - require_finite(fund_dbfs, "fund_dbfs")) / 20
    try:
        a = 10 ** exponent
    except OverflowError:
        raise InvalidValueError("Amplitudenverhältnis a_n ist nicht darstellbar") from None
    return require_positive_finite(a, "Amplitudenverhältnis a_n")


def hn_pct(harm_dbfs: float, fund_dbfs: float) -> float:
    """Hn_pct = 100·a_n."""
    return require_positive_finite(100 * amplitude(harm_dbfs, fund_dbfs), "Hn_pct")


def noise_pct(noise_dbfs: float, fund_dbfs: float) -> float:
    """Noise_pct = 100·10^((noise_dbfs − fund_dbfs)/20)."""
    exponent = (
        require_finite(noise_dbfs, "noise_dbfs") - require_finite(fund_dbfs, "fund_dbfs")
    ) / 20
    try:
        v = 100 * 10**exponent
    except OverflowError:
        raise InvalidValueError("Noise_pct ist nicht darstellbar") from None
    return require_positive_finite(v, "Noise_pct")


def _power_sum(amps, subset) -> float:
    keys = [n for n in amps if subset is None or n in subset]
    if not keys:
        raise ValueError("leere Harmonischenmenge")
    return require_positive_finite(sum(amps[n] * amps[n] for n in keys), "Leistungssumme")


def thd_pct_from_amplitudes(amps, subset=None) -> float:
    """THD_pct = 100·sqrt(Σ_{n∈S} a_n²). ``subset`` ist die Menge S (None = alle)."""
    return require_positive_finite(100 * math.sqrt(_power_sum(amps, subset)), "THD_pct")


def thd_db(thd_pct: float) -> float:
    """THD_dB = 20·log10(THD_pct/100). Im Logarithmusbereich, damit kein Unterlauf entsteht
    (N14).
    """
    value = require_positive_finite(thd_pct, "THD_pct")
    return 20 * (math.log10(value) - 2)


def fund_spl(fund_dbfs: float, spl_offset_db: float) -> float:
    """fund_spl = fund_dbfs + spl_offset_db − 20·log10(√2) (§5).

    Rein rechnerisch. Die Ausgabeunterdrückung (NO_CALIBRATION, CALIBRATION_UNCONFIRMED) gilt
    erst in ``analysis``.
    """
    value = (
        require_finite(fund_dbfs, "fund_dbfs")
        + require_finite(spl_offset_db, "spl_offset_db")
        - _SQRT2_DB
    )
    return require_finite(value, "fund_spl")


@dataclass(frozen=True)
class Check:
    """Vergleich eigener Wert gegen REW-Wert mit Schranke B(REW)."""

    calc: float
    rew: float
    bound: float

    @property
    def diff(self) -> float:
        return self.calc - self.rew

    @property
    def ok(self) -> bool:
        return abs(self.diff) <= self.bound

    @property
    def ratio(self) -> float:
        return abs(self.diff) / self.bound


def check_harmonic(point: DistortionPoint, n: int) -> Check | None:
    """Hn-Prüfung. None, wenn REW-Wert 0 (§5.1; Kennzeichnung über HN_REW_ZERO)."""
    rew = point.rew_harmonics_pct[n]
    if rew == 0:
        return None
    return Check(
        calc=hn_pct(point.harmonics_dbfs[n], point.fund_dbfs), rew=rew, bound=tolerance_bound(rew)
    )


def check_noise(point: DistortionPoint) -> Check | None:
    """Noise-Prüfung. None, wenn REW-Wert 0 (§5.1; Kennzeichnung über NOISE_REW_ZERO)."""
    rew = point.rew_noise_pct
    if rew == 0:
        return None
    return Check(
        calc=noise_pct(point.noise_dbfs, point.fund_dbfs), rew=rew, bound=tolerance_bound(rew)
    )


def check_thd(point: DistortionPoint) -> Check | None:
    """THD-Prüfung. None ohne Harmonische (NO_HARMONICS, §5.2) und bei REW-THD = 0 (siehe
    Modulkopf).
    """
    if not point.has_harmonics or point.rew_thd_pct == 0:
        return None
    amps = {n: amplitude(h, point.fund_dbfs) for n, h in point.harmonics_dbfs.items()}
    return Check(
        calc=thd_pct_from_amplitudes(amps),
        rew=point.rew_thd_pct,
        bound=tolerance_bound(point.rew_thd_pct),
    )


def thd_zero_with_harmonics(point: DistortionPoint) -> bool:
    return point.has_harmonics and point.rew_thd_pct == 0


def hn_zero_with_harmonics(point: DistortionPoint) -> bool:
    return point.has_harmonics and any(v == 0 for v in point.rew_harmonics_pct.values())


def noise_rew_zero(point: DistortionPoint) -> bool:
    """Noise (%) = 0, mit oder ohne Harmonische (Entscheidung Runde 3)."""
    return point.rew_noise_pct == 0


def rew_zero_harmonics(point: DistortionPoint) -> tuple[int, ...]:
    """Harmonische n mit REW-Prozentwert 0 (für den Bericht)."""
    return tuple(n for n, v in sorted(point.rew_harmonics_pct.items()) if v == 0)


def rew_thd_inconsistent(point: DistortionPoint) -> bool:
    """REW_THD_INCONSISTENT: |THD_eigen − T| > 2·B(T) (§6). Faktor 2 OFFEN."""
    c = check_thd(point)
    return c is not None and abs(c.diff) > 2 * c.bound


def thd_between_b_and_2b(point: DistortionPoint) -> bool:
    """Diagnose: B(T) < |THD_eigen − T| <= 2·B(T) (§6, „nur Diagnoseeintrag“)."""
    c = check_thd(point)
    return c is not None and c.bound < abs(c.diff) <= 2 * c.bound


def thd_dbfs_from_harmonics(point: DistortionPoint) -> float:
    """REW-THD-dBFS-Diagnose: 10·log10(Σ_{n∈S} 10^(Hn_dbfs/10)) (§6).

    Berechnet als fund_dbfs + 10·log10(Σ a_n²) im Logarithmusbereich. Die Werte sind mathematisch
    identisch, aber absolute Pegel unterlaufen nicht (N11). Nicht berechenbar → InvalidValueError.
    """
    if not point.has_harmonics:
        raise ValueError("keine Harmonischen")
    fund = require_finite(point.fund_dbfs, "fund_dbfs")
    x = [
        require_finite((require_finite(h, "Hn_dbfs") - fund) / 10, "Hn − fund")
        for h in point.harmonics_dbfs.values()
    ]
    m = max(x)
    s = sum(10 ** (xi - m) for xi in x)  # xi − m <= 0, der größte Term ist 1
    return require_finite(fund + 10 * (m + math.log10(s)), "REW-THD-dBFS-Diagnose")


def rew_thd_dbfs_inconsistent(point: DistortionPoint) -> bool:
    """REW_THD_DBFS_INCONSISTENT: |…| > 1 dB; nur ohne NO_HARMONICS (§6). Schwelle FESTLEGUNG.

    Nicht darstellbare Werte ergeben INVALID_VALUE (N2); eine Ersatzdiagnose gibt es nicht (N18).
    """
    if not point.has_harmonics:
        return False
    return abs(thd_dbfs_from_harmonics(point) - point.rew_thd_dbfs_raw) > 1.0


def _shares(amps, subset):
    power = _power_sum(amps, subset)
    shares = {n: amps[n] * amps[n] / power for n in subset}
    even = sum(shares[n] for n in subset if n % 2 == 0)
    odd = sum(shares[n] for n in subset if n % 2 == 1)
    return power, shares, even, odd


def _h2_h3_db(amps) -> float:
    """H2_H3_db = H2_dbfs − H3_dbfs = 20·log10(a2/a3), berechnet über log10, damit kein Quotient
    überläuft.
    """
    return 20 * (math.log10(amps[2]) - math.log10(amps[3]))


def harmonic_profile(point: DistortionPoint) -> HarmonicProfile | None:
    """Profil (§5.3). None bei NO_HARMONICS (§5.2).

    Harmonische sind immer S = {2..k} (§5). Ohne H3 (S = {2}) entfallen Anteile, even, odd und
    H2_H3_db; PROFILE_INCOMPLETE wird gesetzt (FESTLEGUNG C4).
    """
    if not point.has_harmonics:
        return None
    s = frozenset(point.harmonics_dbfs)
    amps = {n: amplitude(h, point.fund_dbfs) for n, h in point.harmonics_dbfs.items()}
    power = _power_sum(amps, s)
    if 3 not in s:
        return HarmonicProfile(s, amps, power, None, None, None, None, (PROFILE_INCOMPLETE,))
    power, shares, even, odd = _shares(amps, s)
    return HarmonicProfile(s, amps, power, shares, even, odd, _h2_h3_db(amps), ())


@dataclass(frozen=True)
class ProfileComparison:
    """Vergleich zweier Profile auf S∩ = S₁ ∩ S₂ (§5.3). Alle Größen werden auf S∩ neu berechnet."""

    common: frozenset[int]
    thd_pct_first: float
    thd_pct_second: float
    shares_first: dict | None
    shares_second: dict | None
    even_first: float | None
    even_second: float | None
    odd_first: float | None
    odd_second: float | None
    h2_h3_db_first: float | None
    h2_h3_db_second: float | None
    flags: tuple[str, ...]


def compare_profiles(first: HarmonicProfile, second: HarmonicProfile) -> ProfileComparison:
    """THD wird immer auf S∩ berechnet. Anteile, even/odd und H2_H3 nur mit H3 in S∩; sonst
    PROFILE_INCOMPLETE.
    """
    common = first.harmonic_set & second.harmonic_set
    if not common:
        raise ValueError("leere gemeinsame Harmonischenmenge")
    flags: list[str] = []
    if first.harmonic_set != second.harmonic_set:
        flags.append(HARMONIC_SET_MISMATCH)
    thd1 = thd_pct_from_amplitudes(first.amplitudes, common)
    thd2 = thd_pct_from_amplitudes(second.amplitudes, common)
    if 3 not in common:
        flags.append(PROFILE_INCOMPLETE)
        return ProfileComparison(
            common, thd1, thd2, None, None, None, None, None, None, None, None, tuple(flags)
        )
    _, sh1, ev1, od1 = _shares(first.amplitudes, common)
    _, sh2, ev2, od2 = _shares(second.amplitudes, common)
    return ProfileComparison(
        common,
        thd1,
        thd2,
        sh1,
        sh2,
        ev1,
        ev2,
        od1,
        od2,
        _h2_h3_db(first.amplitudes),
        _h2_h3_db(second.amplitudes),
        tuple(flags),
    )
