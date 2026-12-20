import numpy as np
import pytest

from face_value.calibration import reliability, wilson
from face_value.simulate import SimConfig, noisy_forecast, simulate_league


def test_wilson_matches_values_worked_by_hand():
    low, high = wilson(50, 100)
    assert low == pytest.approx(0.4038, abs=1e-4) and high == pytest.approx(0.5962, abs=1e-4)
    low, high = wilson(0, 20)
    assert low == 0.0 and high == pytest.approx(0.1611, abs=1e-4)
    assert wilson(0, 0)[0] != wilson(0, 0)[0]  # NaN when there is nothing to count


def test_wilson_stays_inside_zero_and_one_and_narrows_with_more_data():
    for hits, trials in [(0, 5), (5, 5), (1, 3), (30, 40)]:
        low, high = wilson(hits, trials)
        assert 0.0 <= low <= hits / trials <= high <= 1.0
    assert wilson(500, 1000)[1] - wilson(500, 1000)[0] < wilson(5, 10)[1] - wilson(5, 10)[0]


@pytest.fixture(scope="module")
def league():
    return simulate_league(seed=6, config=SimConfig(seasons=4))


def test_forecasts_that_are_the_truth_sit_on_the_diagonal(league):
    y = np.array([m.result for m in league.matches])
    table = reliability("truth", league.truth, y, bins=10)
    assert table.error < 0.02 and table.n == 3 * len(y)
    inside = sum(b.low <= b.forecast <= b.high for b in table.bins)
    assert inside >= 8


def test_overconfident_forecasts_are_caught(league):
    y = np.array([m.result for m in league.matches])
    sharp = league.truth**2.5
    sharp /= sharp.sum(axis=1, keepdims=True)
    table = reliability("sharp", sharp, y, bins=10)
    honest = reliability("truth", league.truth, y, bins=10)
    assert table.error > 3 * honest.error
    top = table.bins[-1]
    assert top.forecast > top.high  # said it would happen more often than it did
    assert table.bins[0].forecast < table.bins[0].low  # and said it would not more often than not


def test_bins_hold_equal_numbers_and_rise_with_the_forecast(league):
    y = np.array([m.result for m in league.matches])
    rng = np.random.default_rng(0)
    table = reliability("blurry", noisy_forecast(league.truth, 0.3, rng), y, bins=8)
    counts = [b.count for b in table.bins]
    assert max(counts) - min(counts) <= 1 and len(counts) == 8
    forecasts = [b.forecast for b in table.bins]
    assert forecasts == sorted(forecasts)


def test_a_forecaster_that_always_says_the_same_thing_has_one_value_per_bin_and_still_adds_up():
    p = np.tile([0.45, 0.27, 0.28], (300, 1))
    y = np.random.default_rng(0).choice(3, size=300, p=[0.45, 0.27, 0.28])
    table = reliability("flat", p, y, bins=10)
    assert table.n == 900 and table.error < 0.1


def test_bins_with_nothing_in_them_are_left_out_and_the_rest_still_add_up():
    r = reliability("tiny", np.array([[0.5, 0.3, 0.2]]), np.array([0]), bins=10)
    assert len(r.bins) == 3 and sum(b.count for b in r.bins) == 3
    assert r.error == pytest.approx((0.5 + 0.3 + 0.2) / 3)
