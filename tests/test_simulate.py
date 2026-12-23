import warnings
from collections import Counter
from types import SimpleNamespace

import numpy as np
import pytest

from face_value.margin import overround, proportional
from face_value.scoring import BEATS, MIXED, NEITHER, WORSE, WeekResampler, compare
from face_value.simulate import (
    SCENARIOS,
    LastingReplicate,
    PoolReplicate,
    SimConfig,
    _distance,
    _lasting_errors,
    _outcome_probabilities,
    _quote,
    backtest_of,
    confirmed,
    lasting_forecast,
    lasting_log_rates,
    lasting_replicate,
    noisy_forecast,
    outcome_probabilities,
    pool_matches,
    pool_replicate,
    run_control,
    run_pool,
    run_power_curve,
    simulate_league,
    simulate_pool,
    summarise_lasting,
    summarise_pool,
    with_market,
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


def test_a_league_keeps_the_rates_and_teams_its_forecasts_are_made_from(league):
    n = len(league.matches)
    assert league.log_rates.shape == (n, 2)
    rebuilt = np.array(
        [_outcome_probabilities(*np.exp(row)) for row in league.log_rates], dtype=float
    )
    assert np.allclose(rebuilt, league.truth, atol=1e-12)
    names = {}
    for k, m in enumerate(league.matches):
        assert names.setdefault(m.home, league.home_team[k]) == league.home_team[k]
        assert names.setdefault(m.away, league.away_team[k]) == league.away_team[k]
    assert sorted(set(league.home_team)) == list(range(10))
    # a round is a week of five matches in which every team plays once, 18 rounds a season
    counts = Counter(league.rounds)
    assert sorted(counts) == list(range(18 * CONFIG.seasons)) and set(counts.values()) == {5}


def test_the_outcome_probabilities_of_many_matches_are_those_of_each_match():
    rng = np.random.default_rng(0)
    home, away = rng.uniform(0.3, 3.5, 60), rng.uniform(0.3, 3.5, 60)
    one_at_a_time = np.array(
        [_outcome_probabilities(h, a) for h, a in zip(home, away, strict=True)]
    )
    assert np.allclose(outcome_probabilities(home, away), one_at_a_time, atol=1e-12)


def test_the_outcome_probabilities_add_to_one_even_where_many_goals_fall_off_the_grid():
    home, away = np.array([6.0, 9.0, 0.2]), np.array([5.0, 7.0, 0.1])
    found = outcome_probabilities(home, away)
    assert np.allclose(found.sum(axis=1), 1.0, atol=1e-12)
    for k in range(3):
        assert np.allclose(found[k], _outcome_probabilities(home[k], away[k]), atol=1e-12)


def test_a_pool_names_and_numbers_every_team_by_its_league():
    pool = simulate_pool(seed=1, market_noise=0.0, teams=(4, 6), seasons=1)
    assert sorted(set(pool.home_team) | set(pool.away_team)) == list(range(10))
    names = {}
    for k, m in enumerate(pool.matches):
        assert names.setdefault(m.home, pool.home_team[k]) == pool.home_team[k]
        assert names.setdefault(m.away, pool.away_team[k]) == pool.away_team[k]
    assert len(names) == 10
    bt = backtest_of(pool, {}, "proportional")
    assert len({*bt.team_ids[0], *bt.team_ids[1]}) == 10
    # rounds are counted in each league, and 3 and 5 rounds are all that 4 and 6 teams play
    assert pool.rounds.max() == 2 * (6 - 1) - 1 and Counter(pool.rounds)[0] == 2 + 3


def test_each_teams_error_has_the_spread_and_the_persistence_it_is_given():
    rng = np.random.default_rng(0)
    errors = _lasting_errors(rng, 4000, 60, 0.9, 0.1)
    assert errors.shape == (4000, 60)
    assert errors.std() == pytest.approx(0.1, rel=0.03)
    assert errors[:, 0].std() == pytest.approx(0.1, rel=0.05)
    assert np.corrcoef(errors[:, :-1].ravel(), errors[:, 1:].ravel())[0, 1] == pytest.approx(
        0.9, abs=0.02
    )
    fresh = _lasting_errors(rng, 4000, 60, 0.0, 0.1)
    assert abs(np.corrcoef(fresh[:, :-1].ravel(), fresh[:, 1:].ravel())[0, 1]) < 0.03
    never = _lasting_errors(rng, 50, 60, 1.0, 0.1)
    assert np.allclose(never, never[:, :1])


def test_a_forecast_with_no_error_is_the_truth_and_one_with_error_is_not(league):
    rng = np.random.default_rng(1)
    assert np.allclose(lasting_forecast(league, rng, 0.0, 0.9), league.truth, atol=1e-12)
    wrong = lasting_forecast(league, rng, 0.2, 0.9)
    assert wrong.shape == league.truth.shape and np.allclose(wrong.sum(axis=1), 1.0)
    assert np.abs(wrong - league.truth).mean() > 0.01


def test_an_error_that_lasts_is_the_same_error_in_every_match_of_a_pairing(league):
    def error_of_pairing(persistence):
        rng = np.random.default_rng(2)
        log_home, _ = lasting_log_rates(league, rng, 0.2, persistence)
        gap = log_home - league.log_rates[:, 0]
        seen = {}
        for k, m in enumerate(league.matches):
            seen.setdefault((m.home, m.away), []).append(gap[k])
        return seen

    assert all(np.allclose(v, v[0]) for v in error_of_pairing(1.0).values())
    assert not any(np.allclose(v, v[0]) for v in error_of_pairing(0.0).values())


def test_errors_are_drawn_for_each_team_and_each_round_and_for_no_others(league):
    teams = len({*league.home_team, *league.away_team})
    steps = int(league.rounds.max()) + 1
    found_home, found_away = lasting_log_rates(league, np.random.default_rng(5), 0.2, 0.7)
    rng = np.random.default_rng(5)
    attack = _lasting_errors(rng, teams, steps, 0.7, 0.2)
    defence = _lasting_errors(rng, teams, steps, 0.7, 0.2)
    home, away, played = league.home_team, league.away_team, league.rounds
    rates = league.log_rates
    assert np.allclose(found_home, rates[:, 0] + attack[home, played] - defence[away, played])
    assert np.allclose(found_away, rates[:, 1] + attack[away, played] - defence[home, played])


def test_a_quote_puts_the_margin_on_rounds_to_two_places_and_stays_above_the_floor():
    odds = _quote(np.array([0.5, 0.3, 0.2]), 0.05)
    assert odds.as_tuple() == (1.9, 3.17, 4.76)
    assert odds.source == "simulated" and odds.closing
    near_certain = _quote(np.array([0.99, 0.006, 0.004]), 0.05)
    assert near_certain.home == 1.01 and near_certain.away == 238.1


def test_a_teams_attack_and_defence_errors_are_the_same_at_home_and_away(league):
    rng = np.random.default_rng(6)
    log_home, log_away = lasting_log_rates(league, rng, 0.2, 1.0)
    home_error, away_error = {}, {}
    for k, m in enumerate(league.matches):
        home_error[(m.home, m.away)] = log_home[k] - league.log_rates[k, 0]
        away_error[(m.away, m.home)] = log_away[k] - league.log_rates[k, 1]
    a, b, x, y = "Team 01", "Team 02", "Team 03", "Team 04"
    # home error of (h, o) is attack[h] - defence[o], away error of (a, h) is attack[a] - defence[h]
    attack_gap = home_error[(a, x)] - home_error[(b, x)]
    assert away_error[(a, y)] - away_error[(b, y)] == pytest.approx(attack_gap)
    defence_gap = home_error[(x, a)] - home_error[(x, b)]
    assert away_error[(y, a)] - away_error[(y, b)] == pytest.approx(defence_gap)


def test_a_forecast_needs_a_league_that_kept_its_rates_and_sensible_arguments(league):
    rng = np.random.default_rng(0)
    bare = type(league)(league.matches, league.truth, league.market, {}, {})
    with pytest.raises(ValueError, match="did not keep the rates"):
        lasting_forecast(bare, rng, 0.1, 0.5)
    with pytest.raises(ValueError, match="from 0 to 1"):
        lasting_forecast(league, rng, 0.1, 1.5)
    with pytest.raises(ValueError, match="from 0 to 1"):
        lasting_forecast(league, rng, 0.1, -0.1)
    with pytest.raises(ValueError, match="negative"):
        lasting_forecast(league, rng, -0.1, 0.5)


def test_a_new_market_is_the_quote_of_the_probabilities_it_is_given(league):
    fair = lasting_forecast(league, np.random.default_rng(3), 0.1, 0.9)
    quoted = with_market(league, fair)
    odds = np.array([m.odds.as_tuple() for m in quoted.matches])
    assert np.allclose(proportional(odds), fair, atol=0.01)
    assert np.allclose(overround(odds), 0.05, atol=0.01)
    assert np.array_equal(quoted.market, fair) and not np.array_equal(league.market, fair)
    assert [(m.date, m.home, m.away, m.home_goals, m.away_goals) for m in quoted.matches] == [
        (m.date, m.home, m.away, m.home_goals, m.away_goals) for m in league.matches
    ]
    assert quoted.matches[0].odds.closing and quoted.matches[0].odds.source == "simulated"


def test_a_lasting_set_judges_every_forecaster_by_both_intervals_and_depends_only_on_its_index():
    small = {"teams": (6, 6), "seasons": 3}
    cells = [(0.1, 0.9, (0.1, 0.0)), (0.2, 0.0, (0.2,))]
    first = lasting_replicate(3, cells, draws=100, seed=1, **small)
    lasting_replicate(4, cells, draws=100, seed=1, **small)  # another set made in between
    assert lasting_replicate(3, cells, draws=100, seed=1, **small) == first
    assert lasting_replicate(4, cells, draws=100, seed=1, **small) != first
    assert lasting_replicate(3, cells, draws=100, seed=2, **small) != first
    assert [len(found) for found in first] == [2, 1]
    for record in (*first[0], *first[1]):
        assert len(record.verdicts) == len(record.team_verdicts) == len(record.differences) == 2
        assert record.half_width > 0.0
        assert record.team_half_width > 0.0 or record.team_half_width != record.team_half_width
    # a forecaster with no error is better than a market that has some, in the mean at least
    assert first[0][1].differences[0] < first[0][0].differences[0]


def test_a_lasting_set_is_the_market_and_forecasts_judged_by_compare_on_the_same_draws():
    small = {"teams": (6, 6), "seasons": 3}
    (found,) = lasting_replicate(5, [(0.3, 0.9, (0.1,))], draws=150, seed=2, **small)
    league = simulate_pool(2 * 100_000 + 5, 0.0, **small)
    rng = np.random.default_rng([2, 13, 5, 0])
    made = with_market(league, lasting_forecast(league, rng, 0.3, 0.9))
    bt = backtest_of(made, {"f": lasting_forecast(made, rng, 0.1, 0.9)}, "proportional")
    resampler = WeekResampler(bt.weeks(), draws=150, seed=2 + 5)
    by_metric = [compare(bt, "f", metric, resampler) for metric in ("brier", "log loss")]
    (record,) = found
    assert record.verdicts == tuple(c.verdict for c in by_metric)
    assert record.team_verdicts == tuple(c.team_verdict for c in by_metric)
    assert record.differences == tuple(c.difference for c in by_metric)
    assert record.half_width == (by_metric[0].high - by_metric[0].low) / 2.0
    assert record.team_half_width == (by_metric[0].team_high - by_metric[0].team_low) / 2.0
    assert record.market_excess == pytest.approx(
        ((bt.market_probs - made.truth) ** 2).sum(1).mean()
    )
    assert record.excess == pytest.approx(((bt.models["f"] - made.truth) ** 2).sum(1).mean())
    assert record.excess > 0.0 and record.market_excess > 0.0


def test_a_forecast_with_no_error_costs_nothing_against_the_truth_and_one_with_error_does():
    cells = [(0.2, 0.9, (0.2, 0.0))]
    (equal, perfect) = lasting_replicate(1, cells, draws=100, teams=(6, 6), seasons=3)[0]
    assert perfect.excess == pytest.approx(0.0, abs=1e-12)
    assert equal.excess > 0.01 and perfect.market_excess == equal.market_excess > 0.01


def test_the_cost_of_a_forecast_is_its_distance_from_the_truth():
    """The Brier score expected of a forecast is the truth's plus the squared distance to it."""
    rng = np.random.default_rng(3)
    p, q = rng.dirichlet([2.0, 1.0, 1.5], size=(2, 50))

    def expected(forecast):  # the mean Brier score when each outcome comes from the truth
        scores = [((forecast - np.eye(3)[k]) ** 2).sum(axis=1) for k in range(3)]
        return float(sum(q[:, k] * scores[k] for k in range(3)).mean())

    assert _distance(p, q) == pytest.approx(expected(p) - expected(q))
    assert _distance(q, q) == 0.0


def test_a_lasting_replicate_takes_each_field_from_the_comparison_it_belongs_to(monkeypatch):
    def comparison(bt, name, metric, resampler):
        first = metric == "brier"
        return SimpleNamespace(
            verdict=BEATS if first else WORSE,
            team_verdict=NEITHER if first else MIXED,
            difference=-0.01 if first else -1.0,
            low=-0.03 if first else -0.5,
            high=0.01 if first else 0.5,
            team_low=-0.05 if first else -0.7,
            team_high=0.03 if first else 0.7,
        )

    monkeypatch.setattr("face_value.simulate.compare", comparison)
    ((found,),) = lasting_replicate(3, [(0.1, 0.5, (0.1,))], draws=100, teams=(4, 4), seasons=1)
    assert found.verdicts == (BEATS, WORSE) and found.team_verdicts == (NEITHER, MIXED)
    assert found.differences == (-0.01, -1.0)
    assert found.half_width == pytest.approx(0.02)
    assert found.team_half_width == pytest.approx(0.04)


def test_the_cells_of_a_set_share_its_leagues_and_results_and_not_its_errors():
    small = {"teams": (6, 6), "seasons": 3}
    one = lasting_replicate(2, [(0.1, 0.9, (0.0,))], draws=100, seed=0, **small)
    both = lasting_replicate(
        2, [(0.1, 0.9, (0.0,)), (0.1, 0.9, (0.0,))], draws=100, seed=0, **small
    )
    # the same cell in the same place is the same, and in another place it has other errors
    assert both[0] == one[0] and both[1] != both[0]


def test_the_two_intervals_make_a_call_only_where_they_agree():
    assert confirmed(BEATS, BEATS) == BEATS and confirmed(WORSE, WORSE) == WORSE
    assert confirmed(BEATS, NEITHER) == NEITHER and confirmed(NEITHER, BEATS) == NEITHER
    assert confirmed(BEATS, WORSE) == NEITHER and confirmed(MIXED, MIXED) == MIXED


def test_the_results_of_many_lasting_sets_are_counted_by_each_interval_and_by_both():
    def record(week, team, brier_gap, half, team_half=0.002, market=0.01, excess=0.002):
        return LastingReplicate(
            (week,) * 2, (team,) * 2, (brier_gap, 2 * brier_gap), half, team_half, market, excess
        )

    nan = float("nan")
    records = [
        record(BEATS, BEATS, -0.004, 0.002, market=0.010, excess=0.001),
        record(BEATS, WORSE, -0.003, 0.002, 0.004, market=0.012, excess=0.002),
        record(NEITHER, NEITHER, 0.001, 0.002, nan, market=0.014, excess=0.003),
        record(WORSE, WORSE, 0.005, 0.002, market=0.016, excess=0.004),
    ]
    result = summarise_lasting(0.1, 0.9, 0.1, records, matches=100)
    assert (result.size, result.persistence, result.forecaster_size) == (0.1, 0.9, 0.1)
    assert result.replicates == 4 and result.matches == 100
    assert result.week == Counter({BEATS: 2, NEITHER: 1, WORSE: 1})
    assert result.team == Counter({BEATS: 1, NEITHER: 1, WORSE: 2})
    assert result.both == Counter({BEATS: 1, NEITHER: 2, WORSE: 1})
    assert result.share(BEATS, "week") == 0.5 and result.share(BEATS, "team") == 0.25
    assert result.share(WORSE, "week") == 0.25 and result.share(WORSE, "team") == 0.5
    assert result.share(NEITHER, "week") == 0.25 and result.share(NEITHER, "team") == 0.25
    assert result.share(BEATS) == 0.25 and result.share(WORSE, "both") == 0.25
    assert result.share(NEITHER) == 0.5 and result.share(NEITHER, "both") == 0.5
    assert [result.calls(rule) for rule in ("week", "team", "both")] == [3, 3, 2]
    assert result.mean_difference["brier"] == pytest.approx(-0.00025)
    assert result.mean_difference["log loss"] == pytest.approx(-0.0005)
    assert result.spread == pytest.approx(np.std([-0.004, -0.003, 0.001, 0.005], ddof=1))
    assert result.week_error == pytest.approx(0.002 / 1.959964, rel=1e-5)
    assert result.team_error == pytest.approx(np.mean([0.002, 0.004, 0.002]) / 1.959964, rel=1e-5)
    assert result.without_team_interval == 1
    assert result.market_excess == pytest.approx(0.013) and result.excess == pytest.approx(0.0025)
    none = summarise_lasting(0.1, 0.9, 0.1, [record(BEATS, BEATS, -0.1, 0.1, nan)] * 2, 10)
    assert none.team_error != none.team_error and none.without_team_interval == 2
    assert none.spread == 0.0  # two sets that are the same do not spread
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # one set has no spread, and that is said without a warning
        single = summarise_lasting(0.1, 0.9, 0.1, [record(BEATS, BEATS, -0.1, 0.1)], 10)
    assert single.spread != single.spread and single.replicates == 1
