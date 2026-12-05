import json
import math

import pytest

from brace_tracker.records import (
    clean_records,
    load_raw,
    merge_raw,
    parse_observation,
    write_json_atomic,
)
from conftest import raw


@pytest.mark.parametrize(
    "bad",
    [
        None,
        [],
        "x",
        {},
        {"ts": "1", "spot": 1.0, "sigma_annual": 0.5},
        {"ts": True, "spot": 1.0, "sigma_annual": 0.5},
        {"ts": 0, "spot": 1.0, "sigma_annual": 0.5},
        {"ts": 1.5, "spot": 1.0, "sigma_annual": 0.5},
        {"ts": 10, "spot": 0, "sigma_annual": 0.5},
        {"ts": 10, "spot": -1.0, "sigma_annual": 0.5},
        {"ts": 10, "spot": math.nan, "sigma_annual": 0.5},
        {"ts": 10, "spot": math.inf, "sigma_annual": 0.5},
        {"ts": 10, "spot": "70", "sigma_annual": 0.5},
        {"ts": 10, "spot": 70.0, "sigma_annual": -0.1},
        {"ts": 10, "spot": 70.0, "sigma_annual": None},
        {"ts": 10, "spot": True, "sigma_annual": 0.5},
    ],
)
def test_parse_observation_rejects_unusable_records(bad):
    assert parse_observation(bad) is None


def test_parse_observation_accepts_relayer_record(t0):
    obs = parse_observation(raw(t0, 71.965, 0.6842))
    assert obs is not None
    assert (obs.ts, obs.spot, obs.sigma_annual, obs.confident) == (t0, 71.965, 0.6842, True)
    assert obs.tx == f"sig{t0}"


def test_parse_observation_confident_must_be_true(t0):
    for value in (False, None, "true", 1):
        record = raw(t0, 70.0, 0.5)
        record["confident"] = value
        assert parse_observation(record).confident is False
    integral_float = raw(t0, 70.0, 0.5)
    integral_float["ts"] = float(t0)
    assert parse_observation(integral_float).ts == t0


def test_clean_records_dedupes_sorts_and_counts(t0):
    records = [
        raw(t0 + 120, 72.0, 0.5),
        raw(t0, 70.0, 0.5),
        raw(t0 + 60, 71.0, 0.5),
        raw(t0 + 60, 71.5, 0.5),  # same tx as the previous one: duplicate, last copy wins
        {"ts": t0 + 180},  # invalid
        "garbage",  # invalid
    ]
    result = clean_records(records)
    assert [o.ts for o in result.observations] == [t0, t0 + 60, t0 + 120]
    assert result.observations[1].spot == 71.5
    assert result.duplicates == 1
    assert result.invalid == 2


def test_clean_records_without_tx_dedupes_on_ts(t0):
    a = raw(t0, 70.0, 0.5, tx="")
    b = raw(t0, 70.5, 0.5, tx="")
    result = clean_records([a, b])
    assert len(result.observations) == 1 and result.duplicates == 1


def test_merge_raw_keeps_one_copy_per_tx(t0):
    existing = [raw(t0, 70.0, 0.5), raw(t0 + 60, 71.0, 0.5)]
    incoming = [raw(t0 + 60, 71.0, 0.5), raw(t0 + 120, 72.0, 0.5), 42]
    merged = merge_raw(existing, incoming)
    assert [r["ts"] for r in merged] == [t0, t0 + 60, t0 + 120]


def test_two_assets_posting_in_one_second_are_both_kept(t0):
    sol = raw(t0, 70.0, 0.5, tx="sigA")
    other = raw(t0, 70.0, 0.5, tx="sigB")
    assert len(merge_raw([sol], [other])) == 2


def test_load_and_atomic_write_round_trip(tmp_path, t0):
    path = tmp_path / "nested" / "SOL.json"
    assert load_raw(path) == []
    data = [raw(t0, 70.0, 0.5)]
    write_json_atomic(path, data)
    assert load_raw(path) == data
    assert [p.name for p in path.parent.iterdir()] == ["SOL.json"]


def test_load_raw_rejects_non_list(tmp_path):
    path = tmp_path / "SOL.json"
    path.write_text(json.dumps({"not": "a list"}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_raw(path)
