"""Validation, de-duplication and storage of `/history` records.

The relayer's `/history` endpoint returns one JSON object per onchain `post_quotes`
event (see docs/api.md). The tracker stores the raw objects per asset in
``data/<ASSET>.json`` and only converts them to :class:`Observation` when analysing,
so the stored files stay a faithful copy of what the relayer served.
"""

from __future__ import annotations

import json
import math
import os
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Observation:
    """One validated onchain post: the forecast inputs and the price observed at ``ts``."""

    ts: int
    spot: float
    sigma_annual: float
    confident: bool
    tx: str | None = None


@dataclass(frozen=True)
class CleanResult:
    observations: list[Observation]
    invalid: int
    duplicates: int


def _as_int_ts(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if value > 0 else None
    if isinstance(value, float) and math.isfinite(value) and value.is_integer() and value > 0:
        return int(value)
    return None


def _as_finite(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def parse_observation(raw: Any) -> Observation | None:
    """Validate one raw record. Returns None when it cannot be used.

    Requirements: a positive integer ``ts``, a finite ``spot`` > 0 and a finite
    ``sigma_annual`` >= 0. ``confident`` must be the JSON boolean ``true`` to count as
    confident; anything else (missing, null, strings) is treated as not confident.
    """
    if not isinstance(raw, dict):
        return None
    ts = _as_int_ts(raw.get("ts"))
    spot = _as_finite(raw.get("spot"))
    sigma = _as_finite(raw.get("sigma_annual"))
    if ts is None or spot is None or sigma is None or spot <= 0 or sigma < 0:
        return None
    tx = raw.get("tx")
    return Observation(
        ts=ts,
        spot=spot,
        sigma_annual=sigma,
        confident=raw.get("confident") is True,
        tx=tx if isinstance(tx, str) and tx else None,
    )


def record_key(raw: dict[str, Any]) -> tuple[str, Any]:
    """De-duplication key: the transaction signature when present, else the timestamp."""
    tx = raw.get("tx")
    if isinstance(tx, str) and tx:
        return ("tx", tx)
    return ("ts", raw.get("ts"))


def clean_records(raw_records: Iterable[Any]) -> CleanResult:
    """Validate, de-duplicate (last copy wins) and sort records oldest first."""
    by_key: dict[tuple[str, Any], Observation] = {}
    invalid = 0
    duplicates = 0
    for raw in raw_records:
        obs = parse_observation(raw)
        if obs is None:
            invalid += 1
            continue
        key = ("tx", obs.tx) if obs.tx else ("ts", obs.ts)
        if key in by_key:
            duplicates += 1
        by_key[key] = obs
    ordered = sorted(by_key.values(), key=lambda o: (o.ts, o.tx or ""))
    return CleanResult(ordered, invalid, duplicates)


def merge_raw(existing: Iterable[Any], incoming: Iterable[Any]) -> list[dict[str, Any]]:
    """Merge raw relayer records, keeping one copy per key (newest copy wins), oldest first.

    Non-object entries are dropped; records are otherwise stored unmodified.
    """
    merged: dict[tuple[str, Any], dict[str, Any]] = {}
    for raw in [*existing, *incoming]:
        if isinstance(raw, dict):
            merged[record_key(raw)] = raw

    def sort_key(raw: dict[str, Any]) -> tuple[int, str]:
        ts = _as_int_ts(raw.get("ts"))
        tx = raw.get("tx")
        return (ts if ts is not None else 0, tx if isinstance(tx, str) else "")

    return sorted(merged.values(), key=sort_key)


def asset_path(data_dir: Path, asset: str) -> Path:
    return Path(data_dir) / f"{asset.upper()}.json"


def load_raw(path: Path) -> list[Any]:
    """Load a stored asset file. A missing file is an empty history.

    Raises ValueError if the file exists but is not a JSON array.
    """
    path = Path(path)
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path} does not contain a JSON array")
    return data


def write_json_atomic(path: Path, data: Any) -> None:
    """Write JSON through a temporary file and an atomic rename, so a crash or Ctrl+C
    never leaves a half-written history file behind."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)
            handle.write("\n")
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
