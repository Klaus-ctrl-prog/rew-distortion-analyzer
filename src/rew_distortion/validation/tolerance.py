"""Toleranzschranke B(x) gemäß Spezifikation 1.3, §5.1.

``x`` ist immer der von REW gelieferte Prozentwert (THD (%), Hn (%), Noise (%)).
Quantum wird aus dem REW-Wert bestimmt, nie aus dem eigenen Wert.

  B(x) = Quantum(x) / 2 + 1,2·10⁻⁴ · x

Intervalle: 10 <= x → 0,1 ; 1 <= x < 10 → 0,01 ; 0,01 <= x < 1 → 0,001 ; 0 < x < 0,01 → 0,0001.
Für x = 0 ist B nicht definiert; §5.1 sieht keine Toleranzprüfung vor. Der Fall wird
im Code nicht durch ein künstliches Quantum ersetzt (Projektleiter-Entscheidung, Runde 3).
"""

from __future__ import annotations

from ..exceptions import InvalidValueError
from ..numeric import require_finite


def rew_percent_quantum(x: float) -> float | None:
    """Quantum(x) nach §5.1. None für x = 0 (keine Toleranzprüfung)."""
    x = require_finite(x, "Prozentwert")
    if x < 0:
        raise InvalidValueError("Prozentwert muss >= 0 sein")
    if x == 0:
        return None
    if x >= 10:
        return 0.1
    if x >= 1:
        return 0.01
    if x >= 0.01:
        return 0.001
    return 0.0001


def tolerance_bound(x: float) -> float:
    """B(x) = Quantum(x)/2 + 1,2·10⁻⁴·x. Für x = 0 nicht definiert (§5.1)."""
    q = rew_percent_quantum(x)
    if q is None:
        raise ValueError("x = 0: keine Toleranzprüfung (§5.1)")
    return q / 2 + 1.2e-4 * x


def on_quantum_grid(x: float, tol: float = 1e-9) -> bool:
    """True, wenn x auf dem Quantum-Raster seiner Größenordnung liegt (§5.1, §8.2).

    Für x = 0 ist die Prüfung trivial erfüllt.
    """
    q = rew_percent_quantum(x)
    if q is None:
        return True
    return abs(round(x / q) * q - x) <= tol
