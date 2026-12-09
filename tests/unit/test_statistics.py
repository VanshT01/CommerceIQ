import numpy as np
import pytest

from analytics.sellers import wilson_interval
from analytics.statistics import (
    cliffs_delta,
    cliffs_delta_from_counts,
    cramers_v,
    sample_size_two_proportions,
    spearman_ci,
)


def test_cliffs_delta_counts_matches_pairwise_definition():
    a = np.array([1, 1, 2, 5, 5])
    b = np.array([3, 4, 4, 5])
    pairwise = np.mean([np.sign(x - y) for x in a for y in b])
    counts_a = np.bincount(a, minlength=6)[1:]
    counts_b = np.bincount(b, minlength=6)[1:]
    assert cliffs_delta_from_counts(counts_a, counts_b) == pytest.approx(pairwise)
    assert cliffs_delta(a.astype(float), b.astype(float)) == pytest.approx(pairwise)


def test_cliffs_delta_extremes():
    assert cliffs_delta_from_counts(np.array([0, 0, 0, 0, 10]), np.array([10, 0, 0, 0, 0])) == 1.0


def test_wilson_interval_contains_rate_and_is_bounded():
    lo, hi = wilson_interval(np.array([0, 5, 30]), np.array([30, 50, 30]))
    assert (lo >= -1e-12).all() and (hi <= 1 + 1e-12).all()
    assert lo[1] < 0.1 < hi[1] and lo[0] == pytest.approx(0, abs=1e-12) and hi[2] == pytest.approx(1.0)


def test_spearman_ci_brackets_estimate():
    lo, hi = spearman_ci(-0.23, 95000)
    assert lo < -0.23 < hi and hi - lo < 0.02


def test_cramers_v_independent_vs_perfect():
    assert cramers_v(np.array([[50, 50], [50, 50]])) == pytest.approx(0, abs=1e-9)
    assert cramers_v(np.array([[100, 0], [0, 100]])) == pytest.approx(1, abs=0.02)


def test_sample_size_monotone_in_lift_and_validates_input():
    small = sample_size_two_proportions(0.02, 0.50)["n_control"]
    large = sample_size_two_proportions(0.02, 0.10)["n_control"]
    assert large > small > 0
    with pytest.raises(ValueError):
        sample_size_two_proportions(0.0, 0.1)
