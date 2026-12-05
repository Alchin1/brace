"""Small, dependency-free statistics used to score forecast coverage."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from statistics import NormalDist

_STANDARD_NORMAL = NormalDist()

# Relative tolerance used when comparing binomial probabilities (matches SciPy's binomtest).
_LOG_TOLERANCE = math.log1p(1e-7)


def nominal_coverage(k: float) -> float:
    """Probability that a standard normal variable lies within +/- k (68.27% for k=1)."""
    if k < 0 or not math.isfinite(k):
        raise ValueError("k must be a finite, non-negative number")
    return _STANDARD_NORMAL.cdf(k) - _STANDARD_NORMAL.cdf(-k)


def wilson_interval(successes: int, n: int, confidence: float = 0.95) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion.

    Unlike the normal-approximation interval it stays inside [0, 1] and behaves well for
    small samples and proportions near 0 or 1. Returns (nan, nan) when n is 0.
    """
    if not 0 < confidence < 1:
        raise ValueError("confidence must be between 0 and 1")
    if n < 0 or not 0 <= successes <= max(n, 0):
        raise ValueError("need 0 <= successes <= n")
    if n == 0:
        return (math.nan, math.nan)
    z = _STANDARD_NORMAL.inv_cdf(0.5 + confidence / 2)
    p = successes / n
    z2 = z * z
    denom = 1 + z2 / n
    centre = (p + z2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    # The exact bounds at 0 and n successes are 0 and 1; avoid float residue there.
    low = 0.0 if successes == 0 else max(0.0, centre - half)
    high = 1.0 if successes == n else min(1.0, centre + half)
    return (low, high)


def _log_binom_pmf(k: int, n: int, p: float) -> float:
    return (
        math.lgamma(n + 1)
        - math.lgamma(k + 1)
        - math.lgamma(n - k + 1)
        + k * math.log(p)
        + (n - k) * math.log1p(-p)
    )


def binomial_two_sided_p(successes: int, n: int, p: float) -> float:
    """Exact two-sided binomial test p-value for H0: true proportion == p.

    Sums the probability of every outcome that is no more likely than the observed one.
    Returns nan when n is 0.
    """
    if not 0 < p < 1:
        raise ValueError("p must be strictly between 0 and 1")
    if n < 0 or not 0 <= successes <= max(n, 0):
        raise ValueError("need 0 <= successes <= n")
    if n == 0:
        return math.nan
    observed = _log_binom_pmf(successes, n, p)
    total = 0.0
    for k in range(n + 1):
        log_pk = _log_binom_pmf(k, n, p)
        if log_pk <= observed + _LOG_TOLERANCE:
            total += math.exp(log_pk)
    return min(1.0, total)


@dataclass(frozen=True)
class Moments:
    """Summary of a sample: count, mean, sample standard deviation and root mean square."""

    n: int
    mean: float
    std: float
    rms: float


def moments(values: Sequence[float]) -> Moments:
    """Mean, sample standard deviation (n-1) and RMS. Undefined values are nan."""
    n = len(values)
    if n == 0:
        return Moments(0, math.nan, math.nan, math.nan)
    mean = math.fsum(values) / n
    rms = math.sqrt(math.fsum(v * v for v in values) / n)
    std = math.sqrt(math.fsum((v - mean) ** 2 for v in values) / (n - 1)) if n > 1 else math.nan
    return Moments(n, mean, std, rms)
