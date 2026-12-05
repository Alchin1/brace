"""Shared configuration for the Brace accuracy tracker."""

from __future__ import annotations

import os
from pathlib import Path

#: Assets the Brace relayer posts and the tracker evaluates.
ASSETS: tuple[str, ...] = ("SOL", "BTC", "ETH", "XRP", "ZEC")

#: Relayer that serves the `/history` feed. Override with BRACE_RELAYER_URL.
DEFAULT_RELAYER_URL = "https://brace-relayer.ohjaye0.workers.dev"

#: Seconds in the 365-day year the onchain program uses to annualise sigma (math.rs YEAR_SECS).
YEAR_SECONDS = 31_536_000

#: Forecast horizons evaluated by default, label -> seconds.
HORIZONS: dict[str, int] = {"1H": 3_600, "24H": 86_400}

#: Largest gap (seconds) allowed between a forecast's target time and the observation used
#: as the realised price. Posts arrive about once a minute, so 10 minutes tolerates short outages.
DEFAULT_TOLERANCE_SECS = 600

#: Band widths, in multiples of the horizon standard deviation, that are scored.
BAND_MULTIPLIERS: tuple[int, ...] = (1, 2)

#: Rows the relayer returns per `/history` request at most (worker/src/history.ts MAX_ROWS).
RELAYER_PAGE_LIMIT = 10_000

TRACKER_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = TRACKER_DIR / "data"
DEFAULT_REPORT_DIR = TRACKER_DIR / "reports"


def relayer_url() -> str:
    """Relayer base URL, from BRACE_RELAYER_URL when set, without a trailing slash."""
    return os.environ.get("BRACE_RELAYER_URL", DEFAULT_RELAYER_URL).rstrip("/")
