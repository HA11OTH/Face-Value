"""Three models of a football match, each fitted only on matches already played.

Every model has the same two methods. `fit(history)` takes the matches played so far, in date
order, and `predict(home, away)` returns the probabilities of a home win, a draw and an away win.
The back test builds a fresh model for each refit and hands it only matches from before the
first match it will predict, so a model cannot see a result it is asked to forecast.

* BaseRate: how often home wins, draws and away wins have happened. The floor any model
  has to beat.
* Elo: ratings that move after every match, with the goal-difference multiplier used by
  eloratings.net. A rating gap becomes three probabilities through an ordered logistic curve whose
  draw width is fitted to the history.
* Poisson: each side's goals are Poisson with a rate set by its attack, the other side's
  defence and a home advantage (Maher 1982), fitted by weighted maximum likelihood with newer
  matches weighted more (the idea behind Dixon and Coles 1997) and a ridge penalty that keeps a
  team with few matches near the average.

The settings are fixed numbers from the literature, written in the config classes. They are not
tuned on the matches that are scored.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

import numpy as np
from scipy.optimize import minimize, minimize_scalar

from .data import Match

_TINY = 1e-12


class Model(Protocol):
    name: str

    def fit(self, history: Sequence[Match]) -> None: ...

    def predict(self, home: str, away: str) -> np.ndarray: ...


class BaseRate:
    name = "base rate"

    def __init__(self, smoothing: float = 1.0):
        self.smoothing = smoothing
        self.p = np.full(3, 1.0 / 3.0)

    def fit(self, history: Sequence[Match]) -> None:
        counts = np.full(3, self.smoothing, dtype=float)
        for match in history:
            counts[match.result] += 1.0
        self.p = counts / counts.sum()

    def predict(self, home: str, away: str) -> np.ndarray:
        return self.p.copy()


@dataclass(frozen=True)
class EloConfig:
    k: float = 20.0
    home_advantage: float = 65.0  # rating points added to the home side
    initial: float = 1500.0
    scale: float = 400.0


def goal_multiplier(goal_difference: int) -> float:
    """How much more a bigger win moves the ratings (eloratings.net)."""
    gap = abs(goal_difference)
    if gap <= 1:
        return 1.0
    if gap == 2:
        return 1.5
    return (11.0 + gap) / 8.0


def _logistic(x):
    return 1.0 / (1.0 + np.exp(-x))


def elo_probabilities(x, draw_width: float) -> np.ndarray:
    """Home, draw and away probabilities from a rating gap `x` in natural-log units.

    An ordered logistic curve: the home side wins when the gap clears the draw width on one side,
    the away side when it clears it on the other, and the middle is a draw.
    """
    x = np.asarray(x, dtype=float)
    home = _logistic(x - draw_width)
    away = _logistic(-x - draw_width)
    draw = np.clip(1.0 - home - away, _TINY, None)
    p = np.stack([home, draw, away], axis=-1)
    return p / p.sum(axis=-1, keepdims=True)


def fit_draw_width(x: np.ndarray, results: np.ndarray) -> float:
    """The draw width that makes the history most likely, given each match's rating gap."""
    if len(x) == 0:
        return 0.55

    def loss(width: float) -> float:
        p = elo_probabilities(x, width)
        return -float(np.log(np.clip(p[np.arange(len(results)), results], _TINY, None)).sum())

    return float(minimize_scalar(loss, bounds=(1e-3, 3.0), method="bounded").x)


class Elo:
    name = "elo"

    def __init__(self, config: EloConfig | None = None):
        self.config = config or EloConfig()
        self.ratings: dict[str, float] = {}
        self.draw_width = 0.55

    def fit(self, history: Sequence[Match]) -> None:
        cfg = self.config
        ratings: dict[str, float] = defaultdict(lambda: cfg.initial)
        gaps: list[float] = []
        results: list[int] = []
        for match in history:
            gap = ratings[match.home] + cfg.home_advantage - ratings[match.away]
            gaps.append(gap * math.log(10.0) / cfg.scale)
            results.append(match.result)
            expected = 1.0 / (1.0 + 10.0 ** (-gap / cfg.scale))
            score = (1.0, 0.5, 0.0)[match.result]
            move = cfg.k * goal_multiplier(match.home_goals - match.away_goals)
            delta = move * (score - expected)
            ratings[match.home] += delta
            ratings[match.away] -= delta
        self.ratings = dict(ratings)
        self.draw_width = fit_draw_width(np.array(gaps), np.array(results, dtype=int))

    def predict(self, home: str, away: str) -> np.ndarray:
        cfg = self.config
        gap = (
            self.ratings.get(home, cfg.initial) + cfg.home_advantage
            - self.ratings.get(away, cfg.initial)
        )  # fmt: skip
        return elo_probabilities(gap * math.log(10.0) / cfg.scale, self.draw_width)


@dataclass(frozen=True)
class PoissonConfig:
    half_life_days: float = 365.0  # a match this old counts half as much as one played today
    ridge: float = 1.0  # penalty on squared attack and defence, keeping thin evidence near zero
    max_goals: int = 10  # goals per side in the score grid


def outcome_probabilities(home_rate: float, away_rate: float, max_goals: int = 10) -> np.ndarray:
    """Home, draw and away probabilities from two independent Poisson scoring rates."""
    goals = np.arange(max_goals + 1)

    def pmf(rate: float) -> np.ndarray:
        out = np.empty(max_goals + 1)
        out[0] = math.exp(-rate)
        for n in range(1, max_goals + 1):
            out[n] = out[n - 1] * rate / n
        return out

    grid = np.outer(pmf(home_rate), pmf(away_rate))
    home = grid[goals[:, None] > goals[None, :]].sum()
    draw = np.trace(grid)
    away = grid[goals[:, None] < goals[None, :]].sum()
    p = np.array([home, draw, away])
    return p / p.sum()


class Poisson:
    name = "poisson"

    def __init__(self, config: PoissonConfig | None = None):
        self.config = config or PoissonConfig()
        self.index: dict[str, int] = {}
        self.mu = math.log(1.3)
        self.home_advantage = 0.2
        self.attack = np.zeros(0)
        self.defence = np.zeros(0)

    def fit(self, history: Sequence[Match]) -> None:
        cfg = self.config
        if not history:
            return
        teams = sorted({m.home for m in history} | {m.away for m in history})
        self.index = {team: i for i, team in enumerate(teams)}
        n = len(teams)
        home = np.array([self.index[m.home] for m in history])
        away = np.array([self.index[m.away] for m in history])
        goals_home = np.array([m.home_goals for m in history], dtype=float)
        goals_away = np.array([m.away_goals for m in history], dtype=float)
        newest = max(m.date for m in history)
        age = np.array([(newest - m.date).days for m in history], dtype=float)
        weight = 0.5 ** (age / cfg.half_life_days)

        def objective(theta: np.ndarray) -> tuple[float, np.ndarray]:
            mu, advantage = theta[0], theta[1]
            attack, defence = theta[2 : 2 + n], theta[2 + n :]
            log_home = mu + advantage + attack[home] - defence[away]
            log_away = mu + attack[away] - defence[home]
            rate_home, rate_away = np.exp(log_home), np.exp(log_away)
            loss = float(
                (weight * (rate_home - goals_home * log_home + rate_away - goals_away * log_away))
                .sum()
                + cfg.ridge * (attack @ attack + defence @ defence)
            )  # fmt: skip
            err_home = weight * (rate_home - goals_home)
            err_away = weight * (rate_away - goals_away)
            grad = np.zeros_like(theta)
            grad[0] = err_home.sum() + err_away.sum()
            grad[1] = err_home.sum()
            grad[2 : 2 + n] = (
                np.bincount(home, err_home, n) + np.bincount(away, err_away, n)
                + 2.0 * cfg.ridge * attack
            )  # fmt: skip
            grad[2 + n :] = (
                -np.bincount(away, err_home, n) - np.bincount(home, err_away, n)
                + 2.0 * cfg.ridge * defence
            )  # fmt: skip
            return loss, grad

        start = np.zeros(2 + 2 * n)
        start[0] = math.log(max((goals_home.mean() + goals_away.mean()) / 2.0, 0.1))
        fitted = minimize(objective, start, jac=True, method="L-BFGS-B").x
        self.mu, self.home_advantage = float(fitted[0]), float(fitted[1])
        self.attack, self.defence = fitted[2 : 2 + n], fitted[2 + n :]

    def strengths(self) -> dict[str, tuple[float, float]]:
        """Each team's attack and defence, as fitted (zero is average)."""
        return {t: (float(self.attack[i]), float(self.defence[i])) for t, i in self.index.items()}

    def rates(self, home: str, away: str) -> tuple[float, float]:
        def pick(values: np.ndarray, team: str) -> float:
            i = self.index.get(team)
            return float(values[i]) if i is not None else 0.0  # a team never seen is average

        rate_home = math.exp(
            self.mu + self.home_advantage + pick(self.attack, home) - pick(self.defence, away)
        )
        rate_away = math.exp(self.mu + pick(self.attack, away) - pick(self.defence, home))
        return rate_home, rate_away

    def predict(self, home: str, away: str) -> np.ndarray:
        rate_home, rate_away = self.rates(home, away)
        return outcome_probabilities(rate_home, rate_away, self.config.max_goals)


def default_models() -> dict:
    """The models the command line compares with the market, as factories."""
    return {"base rate": BaseRate, "elo": Elo, "poisson": Poisson}
