"""Score Brace's implied-volatility forecasts against the prices that followed.

Method (details and caveats in docs/accuracy-tracker.md):

* Every confident post at time ``t`` is a forecast: spot ``S_t`` and annualised implied
  volatility ``sigma``. Over a horizon ``h`` the model's standard deviation of the log
  return is ``sigma_h = sigma * sqrt(h / year)``.
* The realised price is the spot of the confident post closest to ``t + h``, accepted
  only if it is within ``tolerance`` seconds of the target.
* The standardised move is ``z = ln(S_{t+h} / S_t) / sigma_h``. The forecast "hits" the
  k-sigma band when ``|z| <= k``, i.e. the price stayed inside
  ``[S_t * exp(-k sigma_h), S_t * exp(k sigma_h)]``. A calibrated model hits the 1-sigma
  band about 68.27% of the time and the 2-sigma band about 95.45%.
* Posts arrive every minute, so consecutive forecasts overlap almost completely and are
  far from independent. Confidence intervals and tests are therefore computed on a
  non-overlapping subsample (forecasts at least ``h`` apart) as well as on all forecasts.
"""

from __future__ import annotations

import math
from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from .config import BAND_MULTIPLIERS, DEFAULT_TOLERANCE_SECS, YEAR_SECONDS
from .records import Observation
from .stats import binomial_two_sided_p, moments, nominal_coverage, wilson_interval


@dataclass(frozen=True)
class Outcome:
    """One matured forecast and what happened."""

    ts: int
    realised_ts: int
    spot: float
    realised: float
    sigma_annual: float
    sigma_h: float
    log_return: float
    z: float

    def hit(self, k: float) -> bool:
        return abs(self.z) <= k

    def band(self, k: float) -> tuple[float, float]:
        return (self.spot * math.exp(-k * self.sigma_h), self.spot * math.exp(k * self.sigma_h))


@dataclass
class HorizonEvaluation:
    """All outcomes for one asset and horizon, plus how every other forecast was accounted for."""

    asset: str
    horizon_label: str
    horizon_secs: int
    tolerance_secs: int
    confident_only: bool
    outcomes: list[Outcome] = field(default_factory=list)
    forecasts_considered: int = 0
    pending: int = 0
    skipped_gap: int = 0
    excluded_unconfident: int = 0
    excluded_zero_sigma: int = 0

    def non_overlapping(self) -> list[Outcome]:
        """Greedy subsample of outcomes whose forecast times are at least one horizon apart."""
        picked: list[Outcome] = []
        next_allowed = -math.inf
        for outcome in self.outcomes:
            if outcome.ts >= next_allowed:
                picked.append(outcome)
                next_allowed = outcome.ts + self.horizon_secs
        return picked

    def summary(self, band_multipliers: Sequence[int] = BAND_MULTIPLIERS) -> dict[str, Any]:
        independent = self.non_overlapping()
        result: dict[str, Any] = {
            "asset": self.asset,
            "horizon": self.horizon_label,
            "horizon_secs": self.horizon_secs,
            "tolerance_secs": self.tolerance_secs,
            "confident_only": self.confident_only,
            "forecasts_considered": self.forecasts_considered,
            "evaluated": len(self.outcomes),
            "evaluated_non_overlapping": len(independent),
            "pending": self.pending,
            "skipped_gap": self.skipped_gap,
            "excluded_unconfident": self.excluded_unconfident,
            "excluded_zero_sigma": self.excluded_zero_sigma,
            "first_forecast_utc": _iso(self.outcomes[0].ts) if self.outcomes else None,
            "last_forecast_utc": _iso(self.outcomes[-1].ts) if self.outcomes else None,
            "last_realised_utc": _iso(max(o.realised_ts for o in self.outcomes))
            if self.outcomes
            else None,
        }
        z_all = moments([o.z for o in self.outcomes])
        result["z_mean"] = z_all.mean
        result["z_std"] = z_all.std
        # RMS of z is the realised-to-implied volatility ratio: > 1 means moves were
        # larger than the implied volatility predicted.
        result["z_rms"] = z_all.rms
        result["coverage"] = {
            f"{k}sigma": {
                "nominal": nominal_coverage(k),
                "all": _coverage(self.outcomes, k),
                "non_overlapping": _coverage(independent, k),
            }
            for k in band_multipliers
        }
        return result


def _coverage(outcomes: Sequence[Outcome], k: float) -> dict[str, Any]:
    n = len(outcomes)
    hits = sum(1 for o in outcomes if o.hit(k))
    low, high = wilson_interval(hits, n)
    return {
        "hits": hits,
        "n": n,
        "rate": hits / n if n else math.nan,
        "wilson95_low": low,
        "wilson95_high": high,
        "binomial_p_vs_nominal": binomial_two_sided_p(hits, n, nominal_coverage(k))
        if n
        else math.nan,
    }


def _iso(ts: int) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


def horizon_sigma(sigma_annual: float, horizon_secs: int) -> float:
    """Standard deviation of the log return over ``horizon_secs`` (square-root-of-time)."""
    return sigma_annual * math.sqrt(horizon_secs / YEAR_SECONDS)


def nearest_index(times: Sequence[int], target: int) -> int | None:
    """Index of the value in sorted ``times`` closest to ``target`` (later one on ties)."""
    if not times:
        return None
    i = bisect_left(times, target)
    if i == 0:
        return 0
    if i == len(times):
        return len(times) - 1
    before, after = times[i - 1], times[i]
    return i if after - target <= target - before else i - 1


def evaluate(
    observations: Sequence[Observation],
    horizon_secs: int,
    *,
    asset: str = "",
    horizon_label: str | None = None,
    tolerance_secs: int = DEFAULT_TOLERANCE_SECS,
    confident_only: bool = True,
) -> HorizonEvaluation:
    """Score every forecast in ``observations`` (sorted oldest first) at one horizon.

    With ``confident_only`` (the default) only confident posts are used, both as forecasts
    and as realised prices: the program updates the stored spot only on confident posts, so
    a non-confident post repeats an older price and would bias the comparison.
    """
    if horizon_secs <= 0:
        raise ValueError("horizon_secs must be positive")
    if not 0 <= tolerance_secs < horizon_secs:
        raise ValueError("tolerance_secs must be >= 0 and smaller than the horizon")

    result = HorizonEvaluation(
        asset=asset,
        horizon_label=horizon_label or f"{horizon_secs}s",
        horizon_secs=horizon_secs,
        tolerance_secs=tolerance_secs,
        confident_only=confident_only,
    )
    pool = [o for o in observations if o.confident or not confident_only]
    result.excluded_unconfident = len(observations) - len(pool)
    pool.sort(key=lambda o: o.ts)
    times = [o.ts for o in pool]
    latest = times[-1] if times else None

    for forecast in pool:
        if forecast.sigma_annual <= 0:
            result.excluded_zero_sigma += 1
            continue
        result.forecasts_considered += 1
        target = forecast.ts + horizon_secs
        if latest is None or target > latest:
            result.pending += 1
            continue
        index = nearest_index(times, target)
        if index is None or abs(times[index] - target) > tolerance_secs:
            result.skipped_gap += 1
            continue
        realised = pool[index]
        sigma_h = horizon_sigma(forecast.sigma_annual, horizon_secs)
        log_return = math.log(realised.spot / forecast.spot)
        result.outcomes.append(
            Outcome(
                ts=forecast.ts,
                realised_ts=realised.ts,
                spot=forecast.spot,
                realised=realised.spot,
                sigma_annual=forecast.sigma_annual,
                sigma_h=sigma_h,
                log_return=log_return,
                z=log_return / sigma_h,
            )
        )
    return result
