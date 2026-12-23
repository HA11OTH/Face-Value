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
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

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

    @property
    def model_beats_market(self) -> bool:
        return self.verdict == BEATS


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
