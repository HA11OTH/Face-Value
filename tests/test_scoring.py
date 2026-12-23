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
    team_interval,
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


def season_of_games(teams, rounds):
    """Home and away team numbers for a double round robin played `rounds` times."""
    home, away = [], []
    for _ in range(rounds):
        for a in range(teams):
            for b in range(teams):
                if a != b:
                    home.append(a)
                    away.append(b)
    return np.array(home), np.array(away)


def standard_error(low, high, level=0.95):
    from scipy.stats import norm

    return (high - low) / 2.0 / norm.ppf(0.5 + level / 2.0)


def test_the_team_variance_is_the_sum_over_every_pair_of_matches_that_share_a_team():
    home, away = season_of_games(6, 2)
    rng = np.random.default_rng(3)
    values = rng.normal(0.0, 1.0, len(home))
    low, high = team_interval(values, home, away)
    n, e = len(values), values - values.mean()
    linked = (
        (home[:, None] == home[None, :])
        | (home[:, None] == away[None, :])
        | (away[:, None] == home[None, :])
        | (away[:, None] == away[None, :])
    )
    brute = float(e @ linked.astype(float) @ e)
    assert brute > 0
    assert standard_error(low, high) * n == pytest.approx(brute**0.5)
    assert (low + high) / 2.0 == pytest.approx(values.mean())


def test_when_no_two_matches_are_linked_it_is_the_plain_standard_error_on_average():
    teams = 40
    pairs = [(a, b) for a in range(teams) for b in range(a + 1, teams)]
    home, away = (np.array(side) for side in zip(*pairs, strict=True))
    rng = np.random.default_rng(1)
    ratios = []
    for _ in range(200):
        values = rng.normal(0.0, 1.0, len(home))
        low, high = team_interval(values, home, away)
        plain = values.std(ddof=0) / len(values) ** 0.5
        if low == low:  # a draw with no interval is rare, and left out
            ratios.append((standard_error(low, high) / plain) ** 2)
    assert len(ratios) > 190
    assert 0.8 < np.mean(ratios) < 1.1  # a little under one, because the mean is taken out


def test_a_gap_that_stays_with_a_team_makes_the_interval_wider_than_the_plain_one():
    home, away = season_of_games(20, 3)
    rng = np.random.default_rng(2)
    team_effect = rng.normal(0.0, 1.0, 20)
    values = team_effect[home] + team_effect[away] + rng.normal(0.0, 1.0, len(home))
    low, high = team_interval(values, home, away)
    plain = values.std(ddof=0) / len(values) ** 0.5
    assert standard_error(low, high) > 2.0 * plain


def test_the_team_interval_covers_the_true_mean_about_as_often_as_it_says_when_gaps_are_linked():
    # about as many teams as the planned run has, which is what the interval needs: with a dozen
    # it comes out too narrow
    home, away = season_of_games(60, 1)
    rng = np.random.default_rng(4)
    covered = 0
    sets = 200
    for _ in range(sets):
        effect = rng.normal(0.0, 1.0, 60)
        values = effect[home] + effect[away] + rng.normal(0.0, 1.0, len(home))
        low, high = team_interval(values, home, away)
        covered += low < 0.0 < high
    assert 0.90 < covered / sets < 0.99


def test_the_team_interval_has_nothing_to_say_about_one_match_or_two_teams_alone():
    one = team_interval(np.array([0.3]), np.array([0]), np.array([1]))
    assert one[0] != one[0] and one[1] != one[1]
    # every match involves both teams, so their totals are zero once the mean is taken out
    values = np.array([0.1, 0.4, -0.2, 0.3])
    alone = team_interval(values, np.array([0, 1, 0, 1]), np.array([1, 0, 1, 0]))
    assert alone[0] != alone[0] and alone[1] != alone[1]
    # a gap that never varies has no spread to estimate, which is not an interval of zero width
    steady = team_interval(
        np.full(6, 0.3), np.array([0, 1, 2, 0, 1, 2]), np.array([1, 2, 0, 2, 0, 1])
    )
    assert steady[0] != steady[0] and steady[1] != steady[1]


def test_a_comparison_reads_its_team_interval_the_same_way_it_reads_the_week_interval():
    def one(low, high):
        return Comparison("m", "brier", 0.5, 0.6, -0.1, -0.2, -0.05, 0.99, BEATS, low, high)

    assert one(-0.3, -0.01).team_verdict == BEATS
    assert one(0.01, 0.3).team_verdict == WORSE
    assert one(-0.1, 0.1).team_verdict == NEITHER
    assert one(float("nan"), float("nan")).team_verdict == NEITHER
    assert one(float("nan"), -0.1).team_verdict == NEITHER
    assert one(-0.1, float("nan")).team_verdict == NEITHER
    assert (
        Comparison("m", "brier", 0.5, 0.6, -0.1, -0.2, -0.05, 0.99, BEATS).team_verdict == NEITHER
    )


def test_compare_gives_the_team_interval_beside_the_week_interval():
    league = simulate_league(5, SimConfig(teams=10, seasons=3, market_noise=0.1))
    rng = np.random.default_rng(0)
    bt = backtest_of(league, {"f": noisy_forecast(league.truth, 0.1, rng)}, "proportional")
    found = compare(bt, "f", "brier", WeekResampler(bt.weeks(), draws=300))
    assert found.team_low < found.difference < found.team_high
    home, away = bt.team_ids
    gap = scoring.brier(bt.models["f"], bt.outcomes) - scoring.brier(bt.market_probs, bt.outcomes)
    assert (found.team_low, found.team_high) == team_interval(gap, home, away)


def test_teams_are_numbered_by_name_within_their_league_from_zero():
    league = simulate_league(2, SimConfig(teams=4, seasons=1))
    bt = backtest_of(league, {}, "proportional")
    home, away = bt.team_ids
    assert sorted(set(home) | set(away)) == [0, 1, 2, 3]
    names = {}
    for i, (h, a) in enumerate(zip(home, away, strict=True)):
        assert names.setdefault(bt.home[i], h) == h and names.setdefault(bt.away[i], a) == a
    two_leagues = Backtest(
        dates=bt.dates[:2],
        home=["Team 01", "Team 01"],
        away=["Team 02", "Team 02"],
        outcomes=bt.outcomes[:2],
        odds=bt.odds[:2],
        market={"proportional": bt.market_probs[:2]},
        models={},
        margin_method="proportional",
        leagues=["E0", "D1"],
    )
    first, second = two_leagues.team_ids
    assert len({*first, *second}) == 4 and first[0] != first[1] and second[0] != second[1]
