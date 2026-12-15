"""The back test never lets a model see a result it is asked to forecast."""

import dataclasses
import datetime as dt
from typing import ClassVar

import numpy as np
import pytest

from face_value.backtest import walk_forward
from face_value.data import Match, Odds
from face_value.models import BaseRate, Elo, Poisson
from face_value.simulate import SimConfig, simulate_league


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
