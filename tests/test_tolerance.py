"""Toleranzschranke B(x) und Quantum (Spezifikation 1.3, §5.1, §8.2)."""

import pytest
from rew_distortion.exceptions import InvalidValueError
from rew_distortion.validation.tolerance import (
    on_quantum_grid,
    rew_percent_quantum,
    tolerance_bound,
)


@pytest.mark.parametrize(
    "x, q",
    [
        (0.0099, 0.0001),  # §8.2 Intervallgrenzen
        (0.01, 0.001),
        (0.999, 0.001),
        (1.0, 0.01),
        (9.99, 0.01),
        (10.0, 0.1),
    ],
)
def test_quantum_interval_boundaries(x, q):
    assert rew_percent_quantum(x) == q


def test_quantum_is_none_for_zero():
    assert rew_percent_quantum(0.0) is None


def test_tolerance_bound_formula():
    assert tolerance_bound(10.0) == pytest.approx(0.05 + 0.0012)


def test_tolerance_bound_rejects_zero():
    with pytest.raises(ValueError):
        tolerance_bound(0.0)


@pytest.mark.parametrize("bad", [-0.1, float("nan"), float("inf"), True, "1"])
def test_invalid_percent_rejected(bad):
    with pytest.raises(InvalidValueError):
        rew_percent_quantum(bad)


def test_grid_check():
    assert on_quantum_grid(0.958) is True   # Raster 0,001 bei 0,01 <= x < 1
    assert on_quantum_grid(12.3) is True    # Raster 0,1 bei 10 <= x
    assert on_quantum_grid(12.34) is False
    assert on_quantum_grid(0.0) is True
