"""Collect `/history` records from the Brace relayer into per-asset JSON files.

Each poll asks only for rows at or after the newest stored timestamp (``since``) and
pages forward while the relayer returns full pages, so a long-running collector does not
re-download the whole history every minute.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from . import __version__
from .config import ASSETS, RELAYER_PAGE_LIMIT, relayer_url
from .records import asset_path, load_raw, merge_raw, write_json_atomic

log = logging.getLogger(__name__)

USER_AGENT = f"BraceTracker/{__version__}"
REQUEST_TIMEOUT_SECS = 30
MAX_ATTEMPTS = 3
MAX_PAGES = 50

Fetcher = Callable[[str], Any]


class FetchError(RuntimeError):
    """The relayer could not be reached or returned something that is not a history page."""


def history_url(base_url: str, asset: str, since: int | None, limit: int) -> str:
    query: dict[str, str] = {"asset": asset.upper(), "limit": str(limit)}
    if since is not None:
        query["since"] = str(since)
    return f"{base_url.rstrip('/')}/history?{urllib.parse.urlencode(query)}"


def http_get_json(url: str) -> Any:
    """GET a URL and decode JSON, retrying transient failures with exponential backoff."""
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}
    )
    last_error: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECS) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as error:
            # 4xx other than 429 will not get better by retrying.
            if error.code != 429 and error.code < 500:
                raise FetchError(f"HTTP {error.code} from relayer") from error
            last_error = error
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            last_error = error
        if attempt < MAX_ATTEMPTS:
            time.sleep(2 ** (attempt - 1))
    raise FetchError(f"relayer request failed after {MAX_ATTEMPTS} attempts: {last_error}")


def newest_ts(records: Sequence[Any]) -> int | None:
    stamps = [
        r["ts"]
        for r in records
        if isinstance(r, dict) and isinstance(r.get("ts"), int) and not isinstance(r["ts"], bool)
    ]
    return max(stamps) if stamps else None


def fetch_new_records(
    asset: str,
    since: int | None,
    *,
    base_url: str | None = None,
    fetch: Fetcher = http_get_json,
    page_limit: int = RELAYER_PAGE_LIMIT,
) -> list[Any]:
    """Every record at or after ``since`` (all records when None), paging forward."""
    base = base_url or relayer_url()
    out: list[Any] = []
    cursor = since
    for _ in range(MAX_PAGES):
        page = fetch(history_url(base, asset, cursor, page_limit))
        if not isinstance(page, list):
            raise FetchError(f"expected a JSON array from /history for {asset}")
        out.extend(page)
        if len(page) < page_limit:
            return out
        next_cursor = newest_ts(page)
        if next_cursor is None or (cursor is not None and next_cursor <= cursor):
            # A full page that does not advance the cursor would loop forever.
            log.warning("%s: page did not advance past ts=%s; stopping", asset, cursor)
            return out
        cursor = next_cursor
    log.warning("%s: stopped after %d pages", asset, MAX_PAGES)
    return out


def update_asset(
    data_dir: Path,
    asset: str,
    *,
    base_url: str | None = None,
    fetch: Fetcher = http_get_json,
) -> tuple[int, int]:
    """Fetch new rows for one asset and merge them into its file.

    Returns (rows added, rows stored).
    """
    path = asset_path(data_dir, asset)
    existing = load_raw(path)
    incoming = fetch_new_records(asset, newest_ts(existing), base_url=base_url, fetch=fetch)
    merged = merge_raw(existing, incoming)
    if len(merged) != len(existing) or not path.exists():
        write_json_atomic(path, merged)
    return len(merged) - len(existing), len(merged)


def collect_once(
    data_dir: Path,
    assets: Sequence[str] = ASSETS,
    *,
    base_url: str | None = None,
    fetch: Fetcher = http_get_json,
) -> dict[str, str]:
    """One poll of every asset. A failure on one asset does not stop the others."""
    status: dict[str, str] = {}
    for asset in assets:
        try:
            added, total = update_asset(data_dir, asset, base_url=base_url, fetch=fetch)
            status[asset] = f"ok: +{added} new, {total} stored"
            log.info("%s: +%d new, %d stored", asset, added, total)
        except (FetchError, ValueError, OSError) as error:
            status[asset] = f"error: {error}"
            log.error("%s: %s", asset, error)
    return status


def run_forever(
    data_dir: Path,
    assets: Sequence[str] = ASSETS,
    *,
    interval_secs: int = 60,
    base_url: str | None = None,
) -> None:
    """Poll every ``interval_secs`` until interrupted."""
    log.info(
        "collecting %s from %s every %ss",
        ", ".join(assets),
        base_url or relayer_url(),
        interval_secs,
    )
    while True:
        collect_once(data_dir, assets, base_url=base_url)
        time.sleep(interval_secs)
