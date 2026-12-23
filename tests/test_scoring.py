import numpy as np
import pytest

from face_value import scoring
from face_value.backtest import Backtest
from face_value.scoring import (
    BEATS,
    MIXED,
    NEITHER,
    WORSE,
    Comparison,
    WeekResampler,
    compare,
    overall,
    verdict_for,
)
from face_value.simulate import SimConfig, backtest_of, noisy_forecast, simulate_league


def test_brier_log_loss_and_rps_match_values_worked_by_hand():
    p = np.array([[0.5, 0.3, 0.2]])
    y = np.array([0])
    assert scoring.brier(p, y)[0] == pytest.approx(0.25 + 0.09 + 0.04)
    assert scoring.log_loss(p, y)[0] == pytest.approx(-np.log(0.5))
    assert scoring.rps(p, y)[0] == pytest.approx(0.5 * (0.5**2 + 0.2**2))


def test_guessing_a_third_each_scores_two_thirds_on_brier_whatever_happens():
    p = np.full((3, 3), 1 / 3)
    assert scoring.brier(p, np.array([0, 1, 2])) == pytest.approx([2 / 3] * 3)


def test_rps_counts_a_draw_as_nearer_to_a_home_win_than_an_away_win_is():
    p = np.array([[0.0, 1.0, 0.0]])
    assert (
        scoring.rps(p, np.array([0]))[0]
        < scoring.rps(np.array([[0.0, 0.0, 1.0]]), np.array([0]))[0]
    )


@pytest.mark.parametrize("metric", scoring.METRICS)
def test_the_rules_are_proper_the_true_probabilities_score_best(metric):
    truth = np.array([0.5, 0.3, 0.2])
    rng = np.random.default_rng(0)
    y = rng.choice(3, size=200_000, p=truth)
    score = scoring.SCORERS[metric]

    def mean_score(p):
        return score(np.tile(p, (len(y), 1)), y).mean()

    honest = mean_score(truth)
    for other in ([0.6, 0.25, 0.15], [0.4, 0.3, 0.3], [1 / 3] * 3, [0.5, 0.2, 0.3]):
        assert honest < mean_score(np.array(other))


def test_a_log_loss_is_finite_even_when_a_forecast_gives_zero_to_what_happened():
    assert np.isfinite(scoring.log_loss(np.array([[1.0, 0.0, 0.0]]), np.array([1]))).all()


def test_verdicts_follow_the_whole_interval_and_not_the_middle():
    assert verdict_for(-0.02, -0.001) == BEATS
    assert verdict_for(0.001, 0.02) == WORSE
    assert verdict_for(-0.01, 0.01) == NEITHER
    assert verdict_for(-0.02, 0.0) == NEITHER


def test_two_scores_give_one_verdict_only_when_they_agree():
    for call in (BEATS, WORSE, NEITHER):
        assert overall([call, call]) == call
    for pair in ([BEATS, WORSE], [WORSE, BEATS], [BEATS, NEITHER], [NEITHER, WORSE]):
        assert overall(pair) == MIXED, pair


def test_the_resampler_interval_surrounds_the_mean_and_is_repeatable():
    weeks = np.repeat(np.arange(100), 10)
    values = np.random.default_rng(1).normal(0.3, 1.0, 1000)
    one = WeekResampler(weeks, draws=500, seed=3).interval(values)
    two = WeekResampler(weeks, draws=500, seed=3).interval(values)
    assert one == two and one[0] < values.mean() < one[1]


def test_resampling_whole_weeks_gives_a_wider_interval_when_a_week_moves_together():
    weeks = np.repeat(np.arange(100), 10)
    rng = np.random.default_rng(2)
    shared = np.repeat(rng.normal(0, 1, 100), 10)
    values = shared + rng.normal(0, 0.1, 1000)
    by_week = WeekResampler(weeks, draws=800, seed=0).interval(values)
    by_match = WeekResampler(np.arange(1000), draws=800, seed=0).interval(values)
    assert by_week[1] - by_week[0] > 2 * (by_match[1] - by_match[0])


def make(models, market=None, n=600):
    league = simulate_league(seed=3, config=SimConfig(seasons=2, teams=10))
    bt = backtest_of(league, {}, margin_method="proportional")
    rng = np.random.default_rng(0)
    bt.models = {name: make(bt, league, rng) for name, make in models.items()}
    return bt, league


def test_a_model_that_is_the_market_is_not_distinguishable_from_it():
    bt, _ = make({"copy": lambda bt, lg, rng: bt.market_probs.copy()})
    c = compare(bt, "copy", "brier")
    assert c.difference == pytest.approx(0.0, abs=1e-12) and c.verdict == NEITHER


def test_a_model_that_knows_the_truth_better_beats_the_market_and_one_that_knows_less_does_not():
    bt, _ = make(
        {
            "sharp": lambda bt, lg, rng: lg.truth,
            "vague": lambda bt, lg, rng: np.full(bt.market_probs.shape, 1 / 3),
        }
    )
    for metric in ("brier", "log loss"):
        assert compare(bt, "sharp", metric).verdict in (BEATS, NEITHER)
        assert compare(bt, "vague", metric).verdict == WORSE
    assert (
        compare(bt, "sharp", "log loss").difference
        < 0
        < compare(bt, "vague", "log loss").difference
    )


def test_a_model_given_the_results_in_advance_obviously_beats_the_market():
    def cheat(bt, lg, rng):
        p = np.full((bt.n, 3), 0.05)
        p[np.arange(bt.n), bt.outcomes] = 0.9
        return p

    bt, _ = make({"cheat": cheat})
    c = compare(bt, "cheat", "brier")
    assert c.verdict == BEATS and c.p_better > 0.99 and c.high < 0


def test_compare_all_covers_every_model_and_metric_with_the_same_draws():
    bt, _ = make({"a": lambda b, lg, r: lg.truth, "b": lambda b, lg, r: b.market_probs})
    rows = scoring.compare_all(bt, draws=200, seed=1)
    assert [(c.model, c.metric) for c in rows] == [
        (m, k) for m in ("a", "b") for k in scoring.METRICS
    ]


def test_mean_scores_list_the_market_and_every_model():
    bt, _ = make({"a": lambda b, lg, r: lg.truth})
    table = scoring.mean_scores(bt)
    assert set(table) == {"market", "a"} and set(table["a"]) == set(scoring.METRICS)
    assert set(scoring.market_by_method(bt)) == {"proportional", "power", "shin"}


def test_noise_added_to_the_truth_makes_a_forecast_score_worse():
    league = simulate_league(seed=1, config=SimConfig(seasons=2, teams=10))
    y = np.array([m.result for m in league.matches])
    rng = np.random.default_rng(0)
    sharp = scoring.log_loss(noisy_forecast(league.truth, 0.02, rng), y).mean()
    blurry = scoring.log_loss(noisy_forecast(league.truth, 0.5, rng), y).mean()
    assert sharp < blurry
    assert isinstance(backtest_of(league, {}), Backtest)


def test_a_ratio_interval_with_nothing_counted_is_not_a_number():
    weeks = np.repeat(np.arange(5), 4)
    low, high = WeekResampler(weeks, draws=50).ratio_interval(np.zeros(20), np.zeros(20))
    assert low != low and high != high


def test_a_comparison_knows_whether_the_model_beat_the_market():
    def one(verdict):
        return Comparison("m", "brier", 0.5, 0.6, -0.1, -0.2, -0.05, 0.99, verdict)

    assert one(BEATS).model_beats_market
    assert not one(NEITHER).model_beats_market and not one(WORSE).model_beats_market
