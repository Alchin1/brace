import json
import urllib.parse

import pytest

from brace_tracker import collect
from brace_tracker.collect import (
    FetchError,
    collect_once,
    fetch_new_records,
    history_url,
    newest_ts,
    update_asset,
)
from conftest import raw


class FakeRelayer:
    """In-memory stand-in for /history: honours asset, since and limit like the Worker."""

    def __init__(self, rows):
        self.rows = sorted(rows, key=lambda r: r["ts"])
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        limit = int(query["limit"][0])
        since = int(query["since"][0]) if "since" in query else None
        rows = [r for r in self.rows if since is None or r["ts"] >= since]
        return rows[:limit] if since is not None else rows[-limit:]


def test_history_url_encodes_query():
    url = history_url("https://relayer.example/", "sol", 123, 10)
    parsed = urllib.parse.urlparse(url)
    assert parsed.path == "/history"
    assert urllib.parse.parse_qs(parsed.query) == {
        "asset": ["SOL"],
        "since": ["123"],
        "limit": ["10"],
    }
    assert "since" not in history_url("https://relayer.example", "SOL", None, 10)


def test_newest_ts_ignores_bad_rows(t0):
    assert newest_ts([raw(t0, 1, 1), raw(t0 + 5, 1, 1), {"ts": "x"}, {"ts": True}, 3]) == t0 + 5
    assert newest_ts([]) is None


def test_fetch_pages_forward_until_short_page(t0):
    relayer = FakeRelayer([raw(t0 + 60 * i, 70.0, 0.5) for i in range(25)])
    rows = fetch_new_records("SOL", t0, base_url="https://r", fetch=relayer, page_limit=10)
    assert len({r["tx"] for r in rows}) == 25
    assert len(relayer.calls) == 3


def test_fetch_stops_when_a_full_page_does_not_advance(t0):
    relayer = FakeRelayer([raw(t0, 70.0, 0.5, tx=f"s{i}") for i in range(20)])
    rows = fetch_new_records("SOL", t0, base_url="https://r", fetch=relayer, page_limit=10)
    assert len(rows) == 10
    assert len(relayer.calls) == 1


def test_fetch_rejects_non_list_page():
    with pytest.raises(FetchError):
        fetch_new_records("SOL", None, base_url="https://r", fetch=lambda url: {"error": "x"})


def test_update_asset_merges_incrementally(tmp_path, t0):
    relayer = FakeRelayer([raw(t0 + 60 * i, 70.0, 0.5) for i in range(3)])
    assert update_asset(tmp_path, "SOL", base_url="https://r", fetch=relayer) == (3, 3)
    relayer.rows.append(raw(t0 + 180, 71.0, 0.5))
    assert update_asset(tmp_path, "SOL", base_url="https://r", fetch=relayer) == (1, 4)
    # Second poll asked only from the newest stored ts.
    assert f"since={t0 + 120}" in relayer.calls[-1]
    stored = json.loads((tmp_path / "SOL.json").read_text(encoding="utf-8"))
    assert [r["ts"] for r in stored] == [t0, t0 + 60, t0 + 120, t0 + 180]


def test_collect_once_isolates_failures(tmp_path, t0):
    def fetch(url):
        if "asset=BTC" in url:
            raise FetchError("boom")
        return [raw(t0, 70.0, 0.5)]

    status = collect_once(tmp_path, ["SOL", "BTC"], base_url="https://r", fetch=fetch)
    assert status["SOL"].startswith("ok")
    assert status["BTC"] == "error: boom"
    assert not (tmp_path / "BTC.json").exists()


def test_http_get_json_does_not_retry_client_errors(monkeypatch):
    import urllib.error

    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request.full_url)
        raise urllib.error.HTTPError(request.full_url, 400, "bad", {}, None)

    monkeypatch.setattr(collect.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(collect.time, "sleep", lambda s: None)
    with pytest.raises(FetchError, match="HTTP 400"):
        collect.http_get_json("https://r/history?asset=SOL")
    assert len(calls) == 1


def test_http_get_json_retries_server_errors(monkeypatch):
    import urllib.error

    calls = []

    def fake_urlopen(request, timeout):
        calls.append(1)
        raise urllib.error.HTTPError(request.full_url, 503, "down", {}, None)

    monkeypatch.setattr(collect.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(collect.time, "sleep", lambda s: None)
    with pytest.raises(FetchError, match="after 3 attempts"):
        collect.http_get_json("https://r/history?asset=SOL")
    assert len(calls) == collect.MAX_ATTEMPTS
