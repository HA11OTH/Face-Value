"""Proper scoring rules for three-way forecasts, and a plain answer to "does it beat the market?".

The scores, per match, for probabilities `p` over (home, draw, away) and the result `y`:

* Brier: the squared distance from the outcome, summed over the three outcomes (0 is perfect,
  2 is the worst possible, and always guessing a third scores 0.667).
* Log loss: minus the log of the probability given to what happened. It punishes confident
  mistakes harder than Brier does.
* RPS (ranked probability score): like Brier, but it knows a home win is closer to a draw than
  to an away win. Common in football forecasting.

Lower is better for all three. Each is a proper rule: a forecaster does best by reporting the
probabilities it believes.

Whether a model beats the market is decided from the per-match difference in score between the
model and the market, on the same matches. Its uncertainty comes from a bootstrap that resamples
whole calendar weeks, not single matches, because matches in the same week share conditions and
are not independent. The model "beats the closing line" only when the whole 95% interval of the
difference is below zero.

Resampling weeks does not allow for a model that rates the same team wrongly week after week, so
its score gaps are linked across weeks. `team_interval` is the second look: an interval in which
any two matches that share a team may be linked, whenever they were played.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.stats import norm

from .backtest import Backtest

METRICS = ("brier", "log loss", "rps")
HEADLINE = ("brier", "log loss")  # the two proper scores that decide the verdict
BEATS = "beats the closing line"
WORSE = "worse than the closing line"
NEITHER = "no detectable difference"
MIXED = "mixed"


def overall(verdicts) -> str:
    """The verdict across the headline scores. A call is made only when every score makes it."""
    said = set(verdicts)
    return said.pop() if len(said) == 1 else MIXED


def _one_hot(y: np.ndarray) -> np.ndarray:
    out = np.zeros((len(y), 3))
    out[np.arange(len(y)), y] = 1.0
    return out


def brier(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    return ((p - _one_hot(y)) ** 2).sum(axis=1)


def log_loss(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    return -np.log(np.clip(p[np.arange(len(y)), y], 1e-12, 1.0))


def rps(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    gap = np.cumsum(p, axis=1)[:, :2] - np.cumsum(_one_hot(y), axis=1)[:, :2]
    return 0.5 * (gap**2).sum(axis=1)


SCORERS = {"brier": brier, "log loss": log_loss, "rps": rps}


class WeekResampler:
    """Bootstrap draws that pick whole weeks, with the same picks for every series."""

    def __init__(self, weeks: np.ndarray, draws: int = 2000, seed: int = 0):
        ids, self.inverse = np.unique(weeks, return_inverse=True)
        self.counts = np.bincount(self.inverse).astype(float)
        rng = np.random.default_rng(seed)
        self.pick = rng.integers(0, len(ids), size=(draws, len(ids)))
        self.total = self.counts[self.pick].sum(axis=1)

    def means(self, values: np.ndarray) -> np.ndarray:
        """The mean of `values` in each bootstrap draw."""
        sums = np.bincount(self.inverse, weights=values)
        return sums[self.pick].sum(axis=1) / self.total

    def interval(self, values: np.ndarray, level: float = 0.95) -> tuple[float, float]:
        tail = (1.0 - level) / 2.0 * 100.0
        low, high = np.percentile(self.means(values), [tail, 100.0 - tail])
        return float(low), float(high)

    def ratio_interval(
        self, top: np.ndarray, bottom: np.ndarray, level: float = 0.95
    ) -> tuple[float, float]:
        """An interval for sum(top) / sum(bottom), resampling weeks. NaN when nothing is counted."""
        tops = np.bincount(self.inverse, weights=top)[self.pick].sum(axis=1)
        bottoms = np.bincount(self.inverse, weights=bottom)[self.pick].sum(axis=1)
        keep = bottoms > 0
        if not keep.any():
            return float("nan"), float("nan")
        tail = (1.0 - level) / 2.0 * 100.0
        low, high = np.percentile(tops[keep] / bottoms[keep], [tail, 100.0 - tail])
        return float(low), float(high)


def team_interval(
    values: np.ndarray, home: np.ndarray, away: np.ndarray, level: float = 0.95
) -> tuple[float, float]:
    """An interval for the mean of `values` that lets matches sharing a team be linked.

    `home` and `away` number the two teams of each match, which must differ. The variance of the
    mean is taken as the sum over every pair of matches that share a team, however far apart in
    time, of the product of their departures from the mean. That sum is the squared total of
    each team's departures, added up over the teams, less the squared total of each pair of
    teams' departures, because two matches between the same teams share both of them and are
    counted twice in the first part. Pairs that are in fact unlinked add noise and no bias.
    The interval is the mean plus and minus the normal multiple of the standard error. It is NaN
    when there are fewer than two matches or the variance comes out at zero or below, as it must
    when only two teams play each other. It needs many teams: with a dozen it comes out too narrow,
    and the planned run has about a hundred.
    """
    n = len(values)
    if n < 2:
        return math.nan, math.nan
    centred = values - values.mean()
    teams = int(max(home.max(), away.max())) + 1
    by_team = np.bincount(home, weights=centred, minlength=teams)
    by_team = by_team + np.bincount(away, weights=centred, minlength=teams)
    pair = np.minimum(home, away) * teams + np.maximum(home, away)
    _, inverse = np.unique(pair, return_inverse=True)
    by_pair = np.bincount(inverse, weights=centred)
    variance = float((by_team**2).sum() - (by_pair**2).sum())
    if not variance > 1e-9 * float((centred**2).sum()):
        return math.nan, math.nan
    half = float(norm.ppf(0.5 + level / 2.0)) * math.sqrt(variance) / n
    mean = float(values.mean())
    return mean - half, mean + half


@dataclass(frozen=True)
class Comparison:
    model: str
    metric: str
    model_score: float
    market_score: float
    difference: float  # model minus market: negative means the model scored better
    low: float
    high: float
    p_better: float  # share of bootstrap draws in which the model scored better
    verdict: str
    team_low: float = math.nan  # the interval of `team_interval`, NaN when it has none
    team_high: float = math.nan

    @property
    def model_beats_market(self) -> bool:
        return self.verdict == BEATS

    @property
    def team_verdict(self) -> str:
        """What the team level interval says. It says no difference where it has no interval."""
        if math.isnan(self.team_low) or math.isnan(self.team_high):
            return NEITHER
        return verdict_for(self.team_low, self.team_high)


def verdict_for(low: float, high: float) -> str:
    if high < 0.0:
        return BEATS
    if low > 0.0:
        return WORSE
    return NEITHER


def compare(
    bt: Backtest, model: str, metric: str, resampler: WeekResampler | None = None
) -> Comparison:
    """One model against the market, on one metric, on the same matches."""
    resampler = resampler or WeekResampler(bt.weeks())
    score = SCORERS[metric]
    mine = score(bt.models[model], bt.outcomes)
    theirs = score(bt.market_probs, bt.outcomes)
    gap = mine - theirs
    low, high = resampler.interval(gap)
    team_low, team_high = team_interval(gap, *bt.team_ids)
    return Comparison(
        model=model,
        metric=metric,
        model_score=float(mine.mean()),
        market_score=float(theirs.mean()),
        difference=float(gap.mean()),
        low=low,
        high=high,
        p_better=float((resampler.means(gap) < 0.0).mean()),
        verdict=verdict_for(low, high),
        team_low=team_low,
        team_high=team_high,
    )


def compare_all(bt: Backtest, draws: int = 2000, seed: int = 0) -> list[Comparison]:
    """Every model against the market on every metric, with the same bootstrap draws."""
    resampler = WeekResampler(bt.weeks(), draws=draws, seed=seed)
    return [compare(bt, name, metric, resampler) for name in bt.models for metric in METRICS]


def mean_scores(bt: Backtest) -> dict[str, dict[str, float]]:
    """Mean score of the market and of each model, by metric."""
    sources = {"market": bt.market_probs, **bt.models}
    return {
        name: {metric: float(SCORERS[metric](p, bt.outcomes).mean()) for metric in METRICS}
        for name, p in sources.items()
    }


def market_by_method(bt: Backtest) -> dict[str, dict[str, float]]:
    """Mean score of the market under each way of removing its margin."""
    return {
        method: {metric: float(SCORERS[metric](p, bt.outcomes).mean()) for metric in METRICS}
        for method, p in bt.market.items()
    }
