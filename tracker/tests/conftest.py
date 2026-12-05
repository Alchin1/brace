"""Shared helpers. Every price series in these tests is synthetic and built here; none of it
is, or should be presented as, measured Brace data."""

from __future__ import annotations

import math

import pytest

from brace_tracker.config import YEAR_SECONDS

T0 = 1_794_873_600  # 2026-11-17 00:00 UTC, an arbitrary start time


def sigma_for(horizon_secs: int, sigma_h: float) -> float:
    """Annualised sigma that gives ``sigma_h`` over ``horizon_secs``."""
    return sigma_h / math.sqrt(horizon_secs / YEAR_SECONDS)


def raw(
    ts: int, spot: float, sigma: float, *, confident: bool = True, tx: str | None = None
) -> dict:
    """A record shaped like the relayer's /history output (docs/api.md)."""
    return {
        "ts": ts,
        "asset": "SOL",
        "spot": spot,
        "median": spot,
        "sigma_annual": sigma,
        "horizon_secs": 86_400,
        "k": 3.0,
        "max_ltv": 0.7,
        "effective_ltv": 0.7,
        "confident": confident,
        "points": 8,
        "expiry_ts": ts + 86_400,
        "ticker": "SOL2611172200",
        "tx": tx if tx is not None else f"sig{ts}",
    }


@pytest.fixture
def t0() -> int:
    return T0
