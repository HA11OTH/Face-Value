from collections import Counter

import numpy as np
import pytest

from face_value.margin import overround, proportional
from face_value.scoring import BEATS, MIXED, NEITHER, WORSE, WeekResampler, compare
from face_value.simulate import (
    SCENARIOS,
    PoolReplicate,
    SimConfig,
    backtest_of,
    noisy_forecast,
    pool_matches,
    pool_replicate,
    run_control,
    run_pool,
    run_power_curve,
    simulate_league,
    simulate_pool,
    summarise_pool,
)

CONFIG = SimConfig(seasons=2, teams=10)


@pytest.fixture(scope="module")
def league():
    return simulate_league(seed=4, config=CONFIG)


def test_every_team_plays_every_other_home_and_away_each_season(league):
    per_season = 10 * 9
    assert len(league.matches) == per_season * CONFIG.seasons
    pairs = Counter((m.home, m.away) for m in league.matches)
    assert set(pairs.values()) == {CONFIG.seasons}
    assert len(pairs) == per_season


def test_each_team_plays_once_in_each_weekly_round(league):
    by_date = {}
    for m in league.matches:
        by_date.setdefault(m.date, []).append(m)
    for day, games in by_date.items():
        teams = [t for m in games for t in (m.home, m.away)]
        assert len(teams) == len(set(teams)) == 10, day


def test_matches_come_out_in_date_order_a_week_apart(league):
    dates = [m.date for m in league.matches]
    assert dates == sorted(dates)
    assert {
        (b - a).days for a, b in zip(sorted(set(dates)), sorted(set(dates))[1:], strict=False)
    } <= {
        7,
        364 - 7 * 17,
    }


def test_the_truth_and_the_market_are_probabilities(league):
    for p in (league.truth, league.market):
        assert p.shape == (len(league.matches), 3)
        assert np.allclose(p.sum(axis=1), 1.0) and (p > 0).all()


def test_the_bookmaker_margin_is_about_what_was_asked(league):
    odds = np.array([m.odds.as_tuple() for m in league.matches])
    assert odds.min() >= 1.01
    assert overround(odds).mean() == pytest.approx(0.05, abs=0.01)


def test_goals_follow_the_rates_that_were_set(league):
    home = np.mean([m.home_goals for m in league.matches])
    away = np.mean([m.away_goals for m in league.matches])
    assert 1.3 < home < 1.75 and 1.0 < away < 1.4 and home > away


def test_a_market_with_no_error_prices_the_true_probabilities():
    exact = simulate_league(seed=4, config=SimConfig(seasons=1, teams=10, market_noise=0.0))
    assert np.allclose(exact.market, exact.truth)


def test_the_same_seed_gives_the_same_league_and_another_seed_a_different_one():
    one = simulate_league(seed=9, config=CONFIG)
    again = simulate_league(seed=9, config=CONFIG)
    other = simulate_league(seed=10, config=CONFIG)
    assert one.matches == again.matches and np.array_equal(one.truth, again.truth)
    assert one.matches != other.matches


def test_an_odd_number_of_teams_is_refused():
    with pytest.raises(ValueError, match="even"):
        simulate_league(seed=0, config=SimConfig(teams=9))


def test_a_forecast_with_no_noise_is_the_truth_and_with_noise_still_adds_up():
    truth = np.array([[0.5, 0.3, 0.2], [0.2, 0.3, 0.5]])
    rng = np.random.default_rng(0)
    assert np.allclose(noisy_forecast(truth, 0.0, rng), truth)
    blurry = noisy_forecast(truth, 0.3, rng)
    assert np.allclose(blurry.sum(axis=1), 1.0) and not np.allclose(blurry, truth)


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.name)
def test_the_scorer_says_the_right_thing_when_the_answer_is_known(scenario):
    result = run_control(scenario, leagues=24, seasons=3, draws=300, seed=1)
    opposite = {BEATS: WORSE, WORSE: BEATS}
    for metric in ("brier", "log loss"):
        said = result.verdicts[metric]
        assert sum(said.values()) == 24
        if scenario.should_say == NEITHER:
            # a 95% interval is wrong about one time in twenty, so a few false alarms are expected
            assert said[NEITHER] >= 20, said
        else:
            assert said[scenario.should_say] >= 18, said
            assert said[opposite[scenario.should_say]] == 0, said


def test_a_small_advantage_is_often_missed_in_three_seasons_and_a_big_one_less_so():
    none, full = run_power_curve(leagues=24, seasons=3, draws=300, seed=2, noises=(0.25, 0.0))
    assert none.scenario.candidate_noise == none.scenario.market_noise
    assert none.share("brier", BEATS) <= 0.2
    assert full.share("brier", BEATS) >= 0.65
    assert full.mean_difference < none.mean_difference < 0.003


POOL = {"teams": (4, 6), "seasons": 2}


def test_a_pool_holds_every_leagues_matches_in_date_order():
    pool = simulate_pool(seed=3, market_noise=0.1, **POOL)
    assert len(pool.matches) == pool_matches(**POOL) == 2 * 4 * 3 + 2 * 6 * 5 * 2 // 2
    dates = [m.date for m in pool.matches]
    assert dates == sorted(dates)
    assert pool.truth.shape == pool.market.shape == (len(pool.matches), 3)
    assert np.allclose(pool.truth.sum(axis=1), 1.0) and np.allclose(pool.market.sum(axis=1), 1.0)


def test_each_match_in_a_pool_keeps_its_own_odds_truth_and_market():
    pool = simulate_pool(seed=3, market_noise=0.0, **POOL)
    odds = np.array([m.odds.as_tuple() for m in pool.matches])
    # the odds were made from the market row, up to rounding to two decimals
    assert np.allclose(proportional(odds), pool.market, atol=0.01)
    # a market with no error prices the truth, so the rows are in step with each other too
    assert np.allclose(pool.market, pool.truth)


def test_a_pool_of_one_league_is_that_league_and_the_same_seed_gives_the_same_pool():
    alone = simulate_pool(seed=2, market_noise=0.1, teams=(4,), seasons=1)
    league = simulate_league(20, SimConfig(teams=4, seasons=1, market_noise=0.1))
    assert [m.date for m in alone.matches] == [m.date for m in league.matches]
    assert np.allclose(alone.truth, league.truth) and np.allclose(alone.market, league.market)
    again = simulate_pool(seed=3, market_noise=0.1, **POOL)
    assert np.array_equal(again.truth, simulate_pool(seed=3, market_noise=0.1, **POOL).truth)
    assert not np.array_equal(again.truth, simulate_pool(seed=4, market_noise=0.1, **POOL).truth)


def test_a_pool_holds_from_one_to_ten_leagues():
    with pytest.raises(ValueError, match="one to ten"):
        simulate_pool(seed=0, market_noise=0.1, teams=(), seasons=1)
    with pytest.raises(ValueError, match="one to ten"):
        simulate_pool(seed=0, market_noise=0.1, teams=(2,) * 11, seasons=1)
    assert len(simulate_pool(seed=0, market_noise=0.1, teams=(2,) * 10, seasons=1).matches) == 20


def test_a_set_of_pooled_leagues_judges_every_forecaster_on_the_same_matches():
    big = {"teams": (6, 6), "seasons": 3}
    # a market that is far from the truth is easily beaten by a forecaster that knows it
    knows_the_truth, equal = pool_replicate(0, 1.0, (0.0, 1.0), draws=200, seed=0, **big)
    assert knows_the_truth.verdicts == (BEATS, BEATS)
    assert all(d < 0.0 for d in knows_the_truth.differences)
    assert all(v in (BEATS, NEITHER, WORSE) for v in equal.verdicts)
    # and a market that is close to the truth is lost to by a forecaster that is far off
    (far_off,) = pool_replicate(0, 0.0, (1.5,), draws=200, seed=0, **big)
    assert far_off.verdicts == (WORSE, WORSE)
    assert all(d > 0.0 for d in far_off.differences)
    for record in (knows_the_truth, equal, far_off):
        assert len(record.verdicts) == len(record.differences) == 2
        assert record.half_width > 0.0


def test_a_set_depends_on_its_index_and_seed_and_on_nothing_else():
    args = (0.3, (0.3, 0.1))
    first = pool_replicate(5, *args, draws=100, seed=1, **POOL)
    pool_replicate(2, *args, draws=100, seed=1, **POOL)  # another set made in between
    assert pool_replicate(5, *args, draws=100, seed=1, **POOL) == first
    assert pool_replicate(6, *args, draws=100, seed=1, **POOL) != first
    assert pool_replicate(5, *args, draws=100, seed=2, **POOL) != first


def test_each_set_has_leagues_of_its_own():
    # a forecaster that knows the truth is the same in every set, so only the market and the
    # results can make two sets differ
    (five,) = pool_replicate(5, 1.0, (0.0,), draws=100, seed=1, **POOL)
    (six,) = pool_replicate(6, 1.0, (0.0,), draws=100, seed=1, **POOL)
    assert five.differences != six.differences


def test_a_set_is_made_the_way_its_description_says():
    league = simulate_pool(3, 0.3, **POOL)
    forecast = noisy_forecast(league.truth, 0.1, np.random.default_rng([0, 11, 3]))
    bt = backtest_of(league, {"forecaster 0": forecast}, margin_method="proportional")
    resampler = WeekResampler(bt.weeks(), draws=150, seed=3)
    brier = compare(bt, "forecaster 0", "brier", resampler)
    loss = compare(bt, "forecaster 0", "log loss", resampler)
    (found,) = pool_replicate(3, 0.3, (0.1,), draws=150, seed=0, **POOL)
    assert found.differences == (brier.difference, loss.difference)
    assert found.verdicts == (brier.verdict, loss.verdict)
    assert found.half_width == (brier.high - brier.low) / 2.0


def test_the_results_of_many_sets_are_counted_by_score_and_by_the_rule_across_both():
    def record(verdicts, differences, half_width):
        return PoolReplicate(verdicts, differences, half_width)

    records = [
        record((BEATS, BEATS), (-0.010, -0.020), 0.004),
        record((BEATS, NEITHER), (-0.005, 0.000), 0.006),
        record((NEITHER, NEITHER), (0.001, 0.002), 0.005),
        record((WORSE, WORSE), (0.020, 0.030), 0.005),
    ]
    result = summarise_pool(0.20, 0.25, records, matches=1234)
    assert (result.candidate_noise, result.market_noise) == (0.20, 0.25)
    assert (result.replicates, result.matches) == (4, 1234)
    assert result.verdicts["brier"] == {BEATS: 2, NEITHER: 1, WORSE: 1}
    assert result.verdicts["log loss"] == {BEATS: 1, NEITHER: 2, WORSE: 1}
    assert result.overall == {BEATS: 1, MIXED: 1, NEITHER: 1, WORSE: 1}
    assert result.share(BEATS) == 0.25 and result.share(BEATS, "brier") == 0.5
    assert result.share(NEITHER, "log loss") == 0.5 and result.share(MIXED) == 0.25
    assert result.calls == 2  # the rule called a difference, in either direction, twice
    assert result.mean_difference == pytest.approx({"brier": 0.0015, "log loss": 0.003})
    assert result.mean_half_width == pytest.approx(0.005)


def test_a_run_of_sets_gives_a_result_for_each_forecaster_noise():
    results = run_pool(0.4, (0.4, 0.0), replicates=3, draws=100, seed=1, teams=(4, 4), seasons=2)
    assert [r.candidate_noise for r in results] == [0.4, 0.0]
    for r in results:
        assert r.market_noise == 0.4 and r.replicates == 3
        assert r.matches == pool_matches((4, 4), 2) == 48
        assert sum(r.overall.values()) == 3
        assert all(sum(said.values()) == 3 for said in r.verdicts.values())
    again = [pool_replicate(i, 0.4, (0.4, 0.0), 100, 1, (4, 4), 2) for i in range(3)]
    assert results == [
        summarise_pool(n, 0.4, [a[k] for a in again], 48) for k, n in enumerate((0.4, 0.0))
    ]
