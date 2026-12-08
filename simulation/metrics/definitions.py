"""Shared metric constants and small numeric helpers.

See docs/metrics.md for every formula, unit and limitation.
"""

from __future__ import annotations

import math
from typing import Sequence


# A vehicle counts as waiting while slower than this (m/s).  Same threshold
# as SUMO's own waiting time and halting counts.
HALTING_SPEED_MPS = 0.1

# Simulation assumption, not a measured tolerance: accumulated waiting above
# this many seconds counts as "excessive" in the fairness metrics.
DEFAULT_WAITING_THRESHOLD_S = 90.0

MG_PER_G = 1000.0


def is_halting(speed_mps: float) -> bool:
    return speed_mps < HALTING_SPEED_MPS


def safe_div(numerator: float, denominator: float) -> float | None:
    """``None`` instead of a division error when the population is empty."""

    return None if denominator == 0 else numerator / denominator


def percentile(values: Sequence[float], q: float) -> float | None:
    """Linear-interpolation percentile (NumPy's default method), q in [0, 100]."""

    if not 0 <= q <= 100:
        raise ValueError("q must be within [0, 100]")
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * q / 100
    lower = math.floor(position)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def rounded(value: float | None, digits: int = 3) -> float | None:
    return None if value is None else round(value, digits)
