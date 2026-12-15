"""The models learn what they should, and keep to the interface the back test relies on."""

import datetime as dt
import math

import numpy as np
import pytest

from face_value.data import Match
from face_value.models import (
    BaseRate,
    Elo,
    Poisson,
    elo_probabilities,
    fit_draw_width,
    goal_multiplier,
    outcome_probabilities,
)
from face_value.simulate import SimConfig, simulate_league


def match(day, home, away, hg, ag):
    return Match(dt.date(2023, 8, 1) + dt.timedelta(days=day), home, away, hg, ag)


@pytest.fixture(scope="module")
def league():
    return simulate_league(seed=11, config=SimConfig(seasons=3))


def test_base_rate_is_the_smoothed_frequency_of_results():
    model = BaseRate(smoothing=1.0)
    model.fit([match(0, "A", "B", 1, 0), match(1, "A", "B", 2, 0), match(2, "A", "B", 1, 1)])
    assert model.predict("A", "B") == pytest.approx([3 / 6, 2 / 6, 1 / 6])
    assert BaseRate().predict("x", "y") == pytest.approx([1 / 3] * 3)


def test_goal_multiplier_grows_with_the_margin():
    assert [goal_multiplier(g) for g in (0, 1, -1, 2, 3, -4)] == [1.0, 1.0, 1.0, 1.5, 1.75, 1.875]


def test_elo_gives_a_winner_rating_points_and_takes_them_from_the_loser():
    model = Elo()
    model.fit([match(0, "A", "B", 2, 0)])
    assert model.ratings["A"] > 1500 > model.ratings["B"]
    assert model.ratings["A"] + model.ratings["B"] == pytest.approx(3000.0)


def test_elo_rates_a_team_that_keeps_winning_above_one_that_keeps_losing():
    history = [match(i, "Strong", "Weak", 3, 0) for i in range(30)]
    model = Elo()
    model.fit(history)
    p = model.predict("Strong", "Weak")
    q = model.predict("Weak", "Strong")
    assert p[0] > 0.6 > q[0] and q[2] > p[2]
    assert p.sum() == pytest.approx(1.0) and (p > 0).all()


def test_elo_probabilities_add_up_and_are_symmetric_when_the_gap_is_flipped():
    p = elo_probabilities(0.4, 0.5)
    q = elo_probabilities(-0.4, 0.5)
    assert p.sum() == pytest.approx(1.0)
    assert p[0] == pytest.approx(q[2]) and p[1] == pytest.approx(q[1])


def test_a_wider_draw_width_makes_a_draw_more_likely():
    assert elo_probabilities(0.0, 0.9)[1] > elo_probabilities(0.0, 0.3)[1]


def test_the_fitted_draw_width_follows_how_often_matches_are_drawn():
    gaps = np.zeros(400)
    few = fit_draw_width(gaps, np.array([0, 2] * 190 + [1] * 20))
    many = fit_draw_width(gaps, np.array([0, 2] * 100 + [1] * 200))
    assert many > few


def test_outcome_probabilities_from_poisson_rates_add_up_and_favour_the_stronger_side():
    p = outcome_probabilities(2.0, 0.8)
    assert p.sum() == pytest.approx(1.0) and p[0] > p[2]
    even = outcome_probabilities(1.2, 1.2)
    assert even[0] == pytest.approx(even[2])
    assert outcome_probabilities(0.0001, 0.0001)[1] == pytest.approx(1.0, abs=1e-3)


def test_poisson_finds_the_strengths_and_the_home_advantage_that_made_the_results(league):
    model = Poisson()
    model.fit(league.matches)
    fitted = model.strengths()
    teams = sorted(league.final_attack)
    truth = np.array([league.final_attack[t] - league.final_defence[t] for t in teams])
    found = np.array([fitted[t][0] - fitted[t][1] for t in teams])
    assert np.corrcoef(truth, found)[0, 1] > 0.8
    assert 0.0 < model.home_advantage < 0.5


def test_poisson_treats_a_team_it_has_never_seen_as_average():
    model = Poisson()
    model.fit([match(i, "A", "B", 2, 1) for i in range(20)] + [match(30, "B", "A", 0, 1)])
    p = model.predict("A", "Newcomer")
    assert p.sum() == pytest.approx(1.0)
    rate_home, rate_away = model.rates("Newcomer", "Stranger")
    assert rate_home > rate_away and math.isfinite(rate_away)


def test_poisson_weights_recent_matches_more():
    old = [match(i, "A", "B", 4, 0) for i in range(0, 40)]
    new = [match(900 + i, "A", "B", 0, 4) for i in range(0, 40)]
    forgetful = Poisson()
    forgetful.fit(old + new)
    assert forgetful.predict("A", "B")[0] < 0.2


@pytest.mark.parametrize("factory", [BaseRate, Elo, Poisson])
def test_every_model_returns_three_probabilities_even_with_no_history(factory):
    model = factory()
    model.fit([])
    p = model.predict("A", "B")
    assert p.shape == (3,) and p.sum() == pytest.approx(1.0) and (p > 0).all()
