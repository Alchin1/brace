import math

import pytest

from brace_tracker.records import Observation
from brace_tracker.validation import evaluate, horizon_sigma, nearest_index
from conftest import sigma_for

H = 3_600


def obs(ts, spot, sigma, confident=True):
    return Observation(ts=ts, spot=spot, sigma_annual=sigma, confident=confident, tx=f"s{ts}")


def test_horizon_sigma_square_root_of_time():
    assert horizon_sigma(0.8, 31_536_000) == pytest.approx(0.8)
    assert horizon_sigma(0.8, 31_536_000 // 4) == pytest.approx(0.4)
    assert horizon_sigma(sigma_for(H, 0.01), H) == pytest.approx(0.01)


def test_nearest_index_prefers_closest_then_later():
    times = [0, 60, 120, 180]
    assert nearest_index(times, 61) == 1
    assert nearest_index(times, 90) == 2  # tie goes to the later observation
    assert nearest_index(times, -5) == 0
    assert nearest_index(times, 500) == 3
    assert nearest_index([], 10) is None


def test_hits_follow_the_log_space_bands(t0):
    sigma = sigma_for(H, 0.01)  # 1% standard deviation over one hour
    data = [
        obs(t0, 100.0, sigma),
        obs(t0 + 60, 100.0, sigma),
        obs(t0 + 120, 100.0, sigma),
        obs(t0 + H, 100.0 * math.exp(0.005), sigma),  # z = 0.5 for the t0 forecast
        obs(t0 + H + 60, 100.0 * math.exp(0.015), sigma),  # z = 1.5 for t0+60
        obs(t0 + H + 120, 100.0 * math.exp(-0.025), sigma),  # z = -2.5 for t0+120
    ]
    ev = evaluate(data, H, asset="SOL", horizon_label="1H")
    assert [o.z for o in ev.outcomes] == pytest.approx([0.5, 1.5, -2.5])
    assert [o.hit(1) for o in ev.outcomes] == [True, False, False]
    assert [o.hit(2) for o in ev.outcomes] == [True, True, False]
    lo, hi = ev.outcomes[0].band(1)
    assert lo == pytest.approx(100 * math.exp(-0.01)) and hi == pytest.approx(100 * math.exp(0.01))
    # The three forecasts after the 1H mark have not matured yet.
    assert ev.pending == 3
    assert ev.forecasts_considered == 6


def test_unconfident_posts_are_excluded_by_default(t0):
    sigma = sigma_for(H, 0.01)
    data = [
        obs(t0, 100.0, sigma),
        obs(t0 + H, 50.0, sigma, confident=False),  # stale repeated spot: must not be used
        obs(t0 + H + 30, 100.0, sigma),
    ]
    ev = evaluate(data, H)
    assert ev.excluded_unconfident == 1
    assert len(ev.outcomes) == 1 and ev.outcomes[0].realised == 100.0
    loose = evaluate(data, H, confident_only=False)
    assert loose.excluded_unconfident == 0
    assert loose.outcomes[0].realised == 50.0


def test_data_gaps_are_skipped_not_scored(t0):
    sigma = sigma_for(H, 0.01)
    data = [obs(t0, 100.0, sigma), obs(t0 + H + 601, 100.0, sigma), obs(t0 + 3 * H, 100.0, sigma)]
    ev = evaluate(data, H, tolerance_secs=600)
    # t0's nearest observation is 601 s late; the second forecast's is 2999 s early.
    assert ev.skipped_gap == 2
    assert ev.outcomes == []
    assert ev.pending == 1


def test_observation_before_target_within_tolerance_is_used(t0):
    sigma = sigma_for(H, 0.01)
    data = [obs(t0, 100.0, sigma), obs(t0 + H - 30, 101.0, sigma), obs(t0 + H + 400, 99.0, sigma)]
    ev = evaluate(data, H)
    assert ev.outcomes[0].realised_ts == t0 + H - 30


def test_zero_sigma_forecasts_are_excluded(t0):
    data = [obs(t0, 100.0, 0.0), obs(t0 + H, 100.0, 0.0)]
    ev = evaluate(data, H)
    assert ev.excluded_zero_sigma == 2 and ev.outcomes == []


def test_non_overlapping_subsample_is_one_horizon_apart(t0):
    sigma = sigma_for(H, 0.01)
    data = [obs(t0 + 60 * i, 100.0, sigma) for i in range(0, 3 * 60 + 1)]  # 3 hours, every minute
    ev = evaluate(data, H)
    picked = ev.non_overlapping()
    assert len(ev.outcomes) == 2 * 60 + 1
    assert [o.ts for o in picked] == [t0, t0 + H, t0 + 2 * H]


def test_summary_reports_coverage_and_calibration(t0):
    sigma = sigma_for(H, 0.01)
    data = [obs(t0, 100.0, sigma), obs(t0 + H, 100.0 * math.exp(0.015), sigma)]
    summary = evaluate(data, H, asset="SOL", horizon_label="1H").summary()
    assert summary["evaluated"] == 1
    one = summary["coverage"]["1sigma"]
    assert one["all"]["hits"] == 0 and one["all"]["n"] == 1
    assert one["nominal"] == pytest.approx(0.6827, abs=1e-4)
    assert summary["coverage"]["2sigma"]["non_overlapping"]["hits"] == 1
    assert summary["z_rms"] == pytest.approx(1.5)
    assert summary["first_forecast_utc"].startswith("2026-11-17T00:00:00")


def test_empty_input_is_all_zero(t0):
    summary = evaluate([], H).summary()
    assert summary["evaluated"] == 0 and summary["pending"] == 0
    assert math.isnan(summary["coverage"]["1sigma"]["all"]["rate"])


@pytest.mark.parametrize("horizon, tolerance", [(0, 0), (-1, 0), (600, 600), (600, -1)])
def test_invalid_settings_raise(horizon, tolerance):
    with pytest.raises(ValueError):
        evaluate([], horizon, tolerance_secs=tolerance)
