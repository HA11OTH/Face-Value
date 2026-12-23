"""The back test never lets a model see a result it is asked to forecast."""

import dataclasses
import datetime as dt
import re
from bisect import bisect_left, bisect_right
from itertools import pairwise
from typing import ClassVar

import numpy as np
import pytest

from face_value import backtest
from face_value.backtest import LeakError, season_from_date, stale_pinnacle, walk_forward
from face_value.data import PINNACLE_STALE_FROM, Match, Odds
from face_value.models import BaseRate, Elo, Poisson
from face_value.simulate import SimConfig, backtest_of, simulate_league


@pytest.fixture(scope="module")
def league():
    return simulate_league(seed=5, config=SimConfig(seasons=3, teams=12))


class Spy:
    """A model that remembers the newest match it was shown at its last fit."""

    name = "spy"
    seen: ClassVar[list[tuple[dt.date | None, int]]] = []
    newest: ClassVar[dt.date | None] = None

    def fit(self, history):
        Spy.newest = max((m.date for m in history), default=None)
        Spy.seen.append((Spy.newest, len(history)))

    def predict(self, home, away):
        return np.array([Spy.newest.toordinal() if Spy.newest else 0, 1.0, 1.0])


def test_every_forecast_uses_only_matches_from_before_the_match(league):
    Spy.seen = []
    bt = walk_forward(league.matches, {"spy": Spy}, warmup=100, refit_days=14)
    shown = bt.models["spy"][:, 0].astype(int)
    for date, newest in zip(bt.dates, shown, strict=True):
        assert 0 < newest < date.toordinal()
    assert bt.refits == len(Spy.seen)


def test_a_match_on_the_day_of_the_refit_is_not_in_the_history(league):
    Spy.seen = []
    bt = walk_forward(league.matches, {"spy": Spy}, warmup=100, refit_days=7)
    first = bt.dates[0]
    assert Spy.seen[0][0] < first
    assert Spy.seen[0][1] == sum(m.date < first for m in league.matches)


def test_changing_results_after_a_date_does_not_change_forecasts_before_it(league):
    cutoff = league.matches[len(league.matches) // 2].date
    flipped = [
        dataclasses.replace(m, home_goals=m.away_goals + 3, away_goals=m.home_goals)
        if m.date >= cutoff
        else m
        for m in league.matches
    ]
    models = {"base rate": BaseRate, "elo": Elo, "poisson": Poisson}
    before = walk_forward(league.matches, models, warmup=100, refit_days=14)
    after = walk_forward(flipped, models, warmup=100, refit_days=14)
    early = np.array([d < cutoff for d in before.dates])
    assert early.sum() > 80 and (~early).sum() > 80
    for name in models:
        assert np.allclose(before.models[name][early], after.models[name][early])
    assert not np.allclose(before.models["elo"][~early], after.models["elo"][~early])


def test_the_first_scored_match_has_the_warm_up_behind_it(league):
    bt = walk_forward(league.matches, {"base rate": BaseRate}, warmup=200)
    assert bt.history_at_start >= 200
    assert bt.n == sum(m.date >= bt.dates[0] for m in league.matches)


def test_matches_without_a_price_teach_the_models_but_are_not_scored(league):
    unpriced = [dataclasses.replace(m, odds=None) for m in league.matches[:300]]
    mixed = unpriced + league.matches[300:]
    Spy.seen = []
    bt = walk_forward(mixed, {"spy": Spy}, warmup=100)
    assert bt.n == len(league.matches) - 300
    assert Spy.seen[0][1] >= 300


def test_the_market_comes_back_as_probabilities_by_every_method(league):
    bt = walk_forward(league.matches, {"base rate": BaseRate}, warmup=100)
    assert set(bt.market) == {"proportional", "power", "shin"}
    for p in bt.market.values():
        assert p.shape == (bt.n, 3) and np.allclose(p.sum(axis=1), 1.0)
    assert np.allclose(bt.market_probs, bt.market["shin"])
    assert (bt.odds > 1.0).all()


def test_matches_must_be_in_date_order(league):
    with pytest.raises(ValueError, match="date order"):
        walk_forward(list(reversed(league.matches)), {"base rate": BaseRate}, warmup=10)


def test_a_warm_up_that_leaves_nothing_to_score_is_an_error_that_says_so(league):
    with pytest.raises(ValueError, match="earlier matches behind it"):
        walk_forward(league.matches, {"base rate": BaseRate}, warmup=10_000)


def test_the_odds_source_of_each_scored_match_is_recorded():
    start = dt.date(2023, 8, 1)
    matches = [
        Match(
            start + dt.timedelta(days=i),
            "A",
            "B",
            1,
            0,
            Odds(2.0, 3.4, 3.8, "Pinnacle closing", True),
        )
        for i in range(30)
    ]
    bt = walk_forward(matches, {"base rate": BaseRate}, warmup=10)
    assert bt.sources == {"Pinnacle closing": bt.n}


def test_a_subset_keeps_every_array_in_step(league):
    bt = walk_forward(league.matches, {"base rate": BaseRate, "elo": Elo}, warmup=100)
    keep = np.array([d.year == bt.dates[0].year for d in bt.dates])
    part = bt.subset(keep)
    assert part.n == int(keep.sum()) and 0 < part.n < bt.n
    assert part.dates == [d for d, k in zip(bt.dates, keep, strict=True) if k]
    assert part.odds.shape == (part.n, 3)
    for name in bt.models:
        assert np.array_equal(part.models[name], bt.models[name][keep])
    for method in bt.market:
        assert np.array_equal(part.market[method], bt.market[method][keep])
    assert part.margin_method == bt.margin_method


def test_a_refit_interval_below_one_day_is_refused(league):
    with pytest.raises(ValueError, match="refit_days"):
        walk_forward(league.matches, {"base rate": BaseRate}, warmup=100, refit_days=0)


@pytest.fixture(scope="module")
def both():
    """Two leagues with different results, over the same dates, as the loader would merge them."""
    a = simulate_league(seed=11, config=SimConfig(seasons=3, teams=10))
    b = simulate_league(seed=12, config=SimConfig(seasons=3, teams=10))
    matches = [dataclasses.replace(m, league="AAA") for m in a.matches]
    matches += [dataclasses.replace(m, league="BBB") for m in b.matches]
    return sorted(matches, key=lambda m: (m.date, m.home, m.away))


class LeagueSpy:
    """A model that remembers which leagues were in the history it was fitted on."""

    seen: ClassVar[list[set[str]]] = []

    def fit(self, history):
        LeagueSpy.seen.append({m.league for m in history})

    def predict(self, home, away):
        return np.array([0.4, 0.3, 0.3])


def test_each_league_is_fitted_on_its_own_matches_only(both):
    LeagueSpy.seen = []
    bt = walk_forward(both, {"spy": LeagueSpy}, warmup=100)
    assert LeagueSpy.seen and all(len(leagues) == 1 for leagues in LeagueSpy.seen)
    assert {run.league for run in bt.runs} == {"AAA", "BBB"}


def test_changing_one_leagues_results_leaves_the_other_leagues_forecasts_alone(both):
    flipped = [
        dataclasses.replace(m, home_goals=m.away_goals + 4, away_goals=m.home_goals)
        if m.league == "BBB"
        else m
        for m in both
    ]
    models = {"base rate": BaseRate, "elo": Elo, "poisson": Poisson}
    before = walk_forward(both, models, warmup=100)
    after = walk_forward(flipped, models, warmup=100)
    assert before.n == after.n
    mine = np.array([league == "AAA" for league in before.leagues])
    for name in models:
        assert np.allclose(before.models[name][mine], after.models[name][mine])
        assert not np.allclose(before.models[name][~mine], after.models[name][~mine])


def test_the_leagues_come_back_in_date_order_and_every_row_is_its_own_match(both):
    bt = walk_forward(both, {"base rate": BaseRate}, warmup=100)
    assert all(b >= a for a, b in pairwise(bt.dates))
    truth = {(m.league, m.date, m.home, m.away): m for m in both}
    for i in range(bt.n):
        m = truth[(bt.leagues[i], bt.dates[i], bt.home[i], bt.away[i])]
        assert bt.outcomes[i] == m.result and tuple(bt.odds[i]) == m.odds.as_tuple()
        assert np.allclose(bt.market["shin"][i].sum(), 1.0)
    assert bt.n == sum(run.scored for run in bt.runs)
    assert bt.history_at_start == sum(run.history for run in bt.runs)
    assert bt.refits == sum(run.refits for run in bt.runs)
    assert set(bt.league_labels()) == {"AAA", "BBB"}


def test_a_league_with_nothing_to_score_is_listed_and_the_rest_still_run(both):
    quiet = [dataclasses.replace(m, odds=None) if m.league == "BBB" else m for m in both]
    bt = walk_forward(quiet, {"base rate": BaseRate}, warmup=100)
    assert set(bt.league_labels()) == {"AAA"}
    runs = {run.league: run for run in bt.runs}
    assert runs["BBB"].scored == 0 and runs["BBB"].in_window > 0
    assert runs["BBB"].unpriced == runs["BBB"].in_window and runs["BBB"].first is None
    assert runs["AAA"].scored > 0 and runs["AAA"].unpriced == 0


def test_the_scoring_window_bounds_the_scored_dates_and_not_the_history(league):
    lo, hi = league.matches[len(league.matches) // 2].date, league.matches[-150].date
    Spy.seen = []
    bt = walk_forward(league.matches, {"spy": Spy}, warmup=100, score_from=lo, score_to=hi)
    assert lo <= bt.dates[0] and bt.dates[-1] <= hi
    assert bt.n == sum(lo <= m.date <= hi for m in league.matches)
    assert Spy.seen[0][1] == sum(m.date < bt.dates[0] for m in league.matches)
    assert bt.window == (lo, hi)


def test_a_window_that_ends_before_it_starts_or_holds_no_match_is_an_error(league):
    early, late = dt.date(2001, 1, 1), dt.date(2090, 1, 1)
    with pytest.raises(ValueError, match="ends before it starts"):
        walk_forward(league.matches, {"base rate": BaseRate}, score_from=late, score_to=early)
    with pytest.raises(ValueError, match="a date from 2090-01-01"):
        walk_forward(league.matches, {"base rate": BaseRate}, warmup=10, score_from=late)


def test_matches_in_the_window_without_a_price_are_counted_apart_from_the_scored(league):
    gappy = [
        dataclasses.replace(m, odds=None) if i % 5 == 0 else m for i, m in enumerate(league.matches)
    ]
    bt = walk_forward(gappy, {"base rate": BaseRate}, warmup=100)
    (run,) = bt.runs
    dates = [m.date for m in league.matches]
    assert run.in_window == sum(bisect_left(dates, d) >= 100 for d in dates)
    assert run.scored == bt.n
    assert run.unpriced == run.in_window - run.scored > 0
    assert run.matches == len(league.matches)


def test_the_audit_passes_on_a_run_and_catches_a_forecast_made_with_its_own_match(league):
    bt = walk_forward(league.matches, {"base rate": BaseRate}, warmup=100)
    audit = bt.audit()
    assert audit.recorded and audit.passed and audit.forecasts == bt.n
    assert audit.min_gap_days >= 1 and audit.violations == 0
    bad = bt.fitted_through.copy()
    bad[3] = bt.dates[3].toordinal()
    bt.fitted_through = bad
    assert bt.audit().violations == 1 and not bt.audit().passed


def test_a_back_test_built_by_hand_says_it_has_no_audit_record(league):
    bt = backtest_of(league, {"m": np.full((len(league.matches), 3), 1 / 3)})
    assert not bt.audit().recorded and not bt.audit().passed


def test_a_leak_that_slips_into_the_loop_stops_the_run(league, monkeypatch):
    monkeypatch.setattr(backtest, "bisect_left", bisect_right)  # history would include the day
    with pytest.raises(LeakError, match="had seen a match"):
        walk_forward(league.matches, {"base rate": BaseRate}, warmup=100)


def test_a_season_is_the_one_in_the_file_name_and_else_comes_from_the_date(league):
    named = [dataclasses.replace(m, season="2019/20") for m in league.matches]
    bt = walk_forward(named, {"base rate": BaseRate}, warmup=100)
    assert set(bt.season_labels()) == {"2019/20"}
    plain = walk_forward(league.matches, {"base rate": BaseRate}, warmup=100)
    assert all(re.fullmatch(r"\d{4}/\d{2}", label) for label in plain.season_labels())
    assert len(set(plain.season_labels())) > 1
    assert season_from_date(dt.date(2020, 7, 26)) == "2019/20"
    assert season_from_date(dt.date(2020, 8, 21)) == "2020/21"
    assert season_from_date(dt.date(2021, 1, 2)) == "2020/21"


def test_a_subset_keeps_the_league_season_and_audit_record_in_step(both):
    named = [dataclasses.replace(m, season="2020/21") for m in both]
    bt = walk_forward(named, {"base rate": BaseRate}, warmup=100)
    keep = np.array([league == "BBB" for league in bt.leagues])
    part = bt.subset(keep)
    assert set(part.leagues) == {"BBB"} and set(part.seasons) == {"2020/21"}
    assert len(part.fitted_through) == part.n == int(keep.sum())
    assert part.audit().passed


def with_earlier_prices(matches, every=2, shift=1.04):
    """Give every `every`th match an earlier price a little longer than its closing price."""
    out = []
    for i, m in enumerate(matches):
        if m.odds is not None and i % every == 0:
            home, draw, away = (x * shift for x in m.odds.as_tuple())
            early = Odds(home, draw, away, "Pinnacle, taken before closing", False)
            m = dataclasses.replace(m, earlier=early)
        out.append(m)
    return out


def test_the_earlier_price_comes_back_beside_the_closing_price_and_is_not_what_is_scored(league):
    plain = walk_forward(league.matches, {"base rate": BaseRate}, warmup=100)
    assert plain.early is None and plain.early_market == {} and not plain.has_early
    assert plain.early_rows().tolist() == [False] * plain.n
    matches = with_earlier_prices(league.matches)
    bt = walk_forward(matches, {"base rate": BaseRate}, warmup=100)
    assert bt.has_early and 0 < bt.early_rows().sum() < bt.n
    assert np.array_equal(bt.odds, plain.odds) and np.array_equal(
        bt.market["shin"], plain.market["shin"]
    )
    assert np.array_equal(bt.models["base rate"], plain.models["base rate"])
    have = bt.early_rows()
    assert np.isnan(bt.early[~have]).all() and not np.isnan(bt.early[have]).any()
    assert np.allclose(bt.early[have], bt.odds[have] * 1.04)
    for method, table in bt.early_market.items():
        assert np.isnan(table[~have]).all()
        assert np.allclose(table[have].sum(axis=1), 1.0), method
    assert set(bt.early_market) == set(bt.market)


def test_the_earlier_price_follows_its_match_through_a_subset_and_a_merge(both):
    named = [
        dataclasses.replace(m, earlier=Odds(*(x * 1.05 for x in m.odds.as_tuple()), "early", False))
        if m.league == "BBB" and m.odds is not None
        else m
        for m in both
    ]
    bt = walk_forward(named, {"base rate": BaseRate}, warmup=100)
    is_b = np.array([league == "BBB" for league in bt.leagues])
    # league AAA had no earlier price at all, so its rows are filled with NaN in the merged table
    assert np.array_equal(bt.early_rows(), is_b)
    assert np.isnan(bt.early[~is_b]).all()
    part = bt.subset(is_b)
    assert part.early_rows().all() and part.early.shape == (part.n, 3)
    assert np.allclose(part.early, part.odds * 1.05)
    assert all(np.allclose(table.sum(axis=1), 1.0) for table in part.early_market.values())
    nothing = bt.subset(~is_b)
    assert not nothing.has_early and nothing.early.shape == (nothing.n, 3)


def _priced(day, source="Pinnacle closing", league="E0"):
    odds = Odds(2.0, 3.4, 3.8, source, closing=True)
    return Match(day, f"home {day}", f"away {day}", 1, 0, odds, league)


def _days(first, n):
    return [first + dt.timedelta(days=i) for i in range(n)]


def test_a_pinnacle_price_from_the_day_its_feed_went_stale_counts_and_the_day_before_does_not():
    one_day = dt.timedelta(days=1)
    before, on = PINNACLE_STALE_FROM - one_day, PINNACLE_STALE_FROM
    matches = [_priced(before), _priced(on), _priced(on + one_day)]
    assert stale_pinnacle(matches, warmup=0) == 2
    assert stale_pinnacle(matches[:1], warmup=0) == 0


def test_only_matches_that_would_be_scored_are_counted_for_stale_prices():
    matches = [_priced(d) for d in _days(PINNACLE_STALE_FROM, 6)]
    assert stale_pinnacle(matches, warmup=0) == 6
    assert stale_pinnacle(matches, warmup=2) == 4  # the warm up is never scored
    day = PINNACLE_STALE_FROM
    assert stale_pinnacle(matches, warmup=0, score_from=day + dt.timedelta(days=3)) == 3
    assert stale_pinnacle(matches, warmup=0, score_to=day + dt.timedelta(days=1)) == 2
    unpriced = [dataclasses.replace(m, odds=None) for m in matches]
    assert stale_pinnacle(unpriced, warmup=0) == 0


def test_each_league_has_its_own_warm_up_when_stale_prices_are_counted():
    days = _days(PINNACLE_STALE_FROM, 4)
    both = sorted(
        [_priced(d, league="E0") for d in days] + [_priced(d, league="D1") for d in days],
        key=lambda m: m.date,
    )
    assert stale_pinnacle(both, warmup=0) == 8
    assert stale_pinnacle(both, warmup=3) == 2  # one match in each league is past a warm up of 3


def test_only_a_price_that_came_from_pinnacle_is_counted_as_stale():
    day = PINNACLE_STALE_FROM
    mixed = [
        _priced(day, "Pinnacle closing"),
        _priced(day + dt.timedelta(days=1), "Pinnacle, taken before closing"),
        _priced(day + dt.timedelta(days=2), "market average closing"),
        _priced(day + dt.timedelta(days=3), "Bet365 closing"),
    ]
    assert stale_pinnacle(mixed, warmup=0) == 2
