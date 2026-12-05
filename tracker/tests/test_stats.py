import math

import pytest

from brace_tracker.stats import (
    binomial_two_sided_p,
    moments,
    nominal_coverage,
    wilson_interval,
)


def test_nominal_coverage_matches_normal_table():
    assert nominal_coverage(1) == pytest.approx(0.682689492, abs=1e-9)
    assert nominal_coverage(2) == pytest.approx(0.954499736, abs=1e-9)
    assert nominal_coverage(0) == 0
    with pytest.raises(ValueError):
        nominal_coverage(-1)
    with pytest.raises(ValueError):
        nominal_coverage(math.inf)


def test_wilson_interval_known_values():
    low, high = wilson_interval(8, 10)
    assert low == pytest.approx(0.4902, abs=1e-4)
    assert high == pytest.approx(0.9433, abs=1e-4)


def test_wilson_interval_edges_stay_in_unit_range():
    low, high = wilson_interval(0, 5)
    assert low == 0 and 0 < high < 1
    low, high = wilson_interval(5, 5)
    assert 0 < low < 1 and high == 1
    assert all(math.isnan(v) for v in wilson_interval(0, 0))


def test_wilson_interval_rejects_bad_input():
    with pytest.raises(ValueError):
        wilson_interval(6, 5)
    with pytest.raises(ValueError):
        wilson_interval(-1, 5)
    with pytest.raises(ValueError):
        wilson_interval(1, 5, confidence=1.0)


def test_binomial_p_matches_exact_values():
    # Reference values from the exact binomial distribution (same as scipy.stats.binomtest).
    assert binomial_two_sided_p(3, 10, 0.5) == pytest.approx(0.34375)
    assert binomial_two_sided_p(10, 10, 0.5) == pytest.approx(2 / 1024)
    assert binomial_two_sided_p(5, 10, 0.5) == pytest.approx(1.0)
    assert math.isnan(binomial_two_sided_p(0, 0, 0.5))


def test_binomial_p_asymmetric_null():
    # Observing exactly the expected count is never significant.
    assert binomial_two_sided_p(68, 100, 0.68) > 0.9
    # Far below nominal 2-sigma coverage is strongly significant.
    assert binomial_two_sided_p(70, 100, 0.9545) < 1e-6


def test_binomial_p_rejects_bad_input():
    with pytest.raises(ValueError):
        binomial_two_sided_p(1, 10, 0)
    with pytest.raises(ValueError):
        binomial_two_sided_p(11, 10, 0.5)


def test_moments():
    m = moments([1.0, 2.0, 3.0, 4.0])
    assert m.n == 4
    assert m.mean == pytest.approx(2.5)
    assert m.std == pytest.approx(math.sqrt(5 / 3))
    assert m.rms == pytest.approx(math.sqrt(7.5))
    single = moments([2.0])
    assert single.mean == 2.0 and math.isnan(single.std)
    empty = moments([])
    assert empty.n == 0 and math.isnan(empty.mean)
