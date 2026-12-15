from collections import Counter

import numpy as np
import pytest

from face_value.margin import overround
from face_value.scoring import BEATS, NEITHER, WORSE
from face_value.simulate import (
    SCENARIOS,
    SimConfig,
    noisy_forecast,
    run_control,
    run_power_curve,
    simulate_league,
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
