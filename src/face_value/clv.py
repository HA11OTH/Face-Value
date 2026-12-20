"""Closing line value: did the market move toward a model's bets before the close?

Profit from a few thousand bets is mostly luck, because it depends on who won. Whether the market
later agreed with a bet does not. For each scored match that has the same bookmaker's price from
before the close, a model's bet is chosen from that earlier price by the rule used for profit
everywhere else (the side with the largest edge, if the edge is above a threshold). It is then
judged against the close in two ways, neither of which looks at the result:

* movement: how far the fair probability of the backed side rose between the earlier price and
  the close, in probability points. Positive means the market came round to the model's side.
* value: what the bet is worth per unit staked at the earlier odds if the closing fair
  probability is the true one, after commission on winnings: p * (odds - 1) * (1 - commission)
  - (1 - p).

A model that learns only from past results cannot see the odds, so how far it disagrees with the
earlier price is not tied to the news that arrives between the two prices. Picking the biggest
disagreements therefore does not, by itself, pick bets the market will go on to like, and a
positive average is evidence that the model knew something the earlier price did not.

One thing does tilt the average, and it is not skill. A price from before the close carries noise
that the close does not, so how far a side moves depends on where its earlier price started,
whatever any model thinks, and a big disagreement tends to sit at an extreme price. So each bet is
compared with the average over every side of every match whose earlier probability was in the same
band, and the interval is for the difference from that average.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .backtest import Backtest
from .margin import METHODS
from .scoring import WeekResampler

BANDS = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7)  # edges between the bands of earlier probability

# Fixed before any real run. With thousands of bets an interval can sit just clear of zero for a
# difference that the margin and the commission would swallow, so a verdict needs the whole
# interval beyond these as well: a tenth of a percentage point of probability, and half a percent
# of the stake.
MIN_MOVE = 0.001
MIN_VALUE = 0.005

TOWARD = "moved toward the bets"
AWAY = "moved away from the bets"
NO_MOVE = "no detectable move"
TINY_MOVE = "a move too small to count"
WORTH_MORE = "worth more than similar bets"
WORTH_LESS = "worth less than similar bets"
NO_DIFFERENCE = "no detectable difference"
TINY_DIFFERENCE = "a difference too small to count"
NO_BETS = "no bets"


@dataclass(frozen=True)
class Clv:
    model: str
    margin: str  # the method that took the margin out of both prices
    threshold: float
    commission: float
    scored: int  # matches scored in the run
    matches: int  # of those, matches that have an earlier price
    bets: int
    by_side: tuple[int, int, int]  # bets on a home win, a draw and an away win
    movement: float  # average rise of the backed side's fair probability, earlier price to close
    movement_baseline: float  # the same, averaged over sides that started in the same bands
    movement_low: float  # interval for the difference between the two
    movement_high: float
    value: float  # average value per unit staked at the earlier odds, if the close is right
    value_baseline: float
    value_low: float
    value_high: float

    @property
    def movement_excess(self) -> float:
        return self.movement - self.movement_baseline

    @property
    def value_excess(self) -> float:
        return self.value - self.value_baseline

    @property
    def verdict(self) -> str:
        """Whether the market moved toward the bets by more than toward similar sides."""
        if not self.bets:
            return NO_BETS
        return _verdict(
            self.movement_low, self.movement_high, MIN_MOVE, TOWARD, AWAY, NO_MOVE, TINY_MOVE
        )

    @property
    def value_verdict(self) -> str:
        """Whether the bets were worth more at the earlier odds than similar sides were."""
        if not self.bets:
            return NO_BETS
        return _verdict(
            self.value_low,
            self.value_high,
            MIN_VALUE,
            WORTH_MORE,
            WORTH_LESS,
            NO_DIFFERENCE,
            TINY_DIFFERENCE,
        )


def _verdict(low: float, high: float, floor: float, above: str, below: str, none: str, tiny: str):
    """`above` or `below` when the whole interval is beyond the floor, `none` when it holds zero."""
    if low > floor:
        return above
    if high < -floor:
        return below
    return tiny if low > 0.0 or high < 0.0 else none


def _band(probability: np.ndarray) -> np.ndarray:
    return np.digitize(probability, BANDS)


def _band_means(band: np.ndarray, values: np.ndarray) -> np.ndarray:
    """The average of `values` within each band, for every band that has a side in it."""
    size = len(BANDS) + 1
    counts = np.bincount(band, minlength=size)
    return np.bincount(band, weights=values, minlength=size) / np.maximum(counts, 1)


def clv(
    bt: Backtest,
    model: str,
    threshold: float = 0.05,
    commission: float = 0.02,
    margin: str | None = None,
    resampler: WeekResampler | None = None,
) -> Clv:
    """Closing line value of one model's bets, taken at the earlier price. See the module text."""
    margin = margin or bt.margin_method
    if margin not in METHODS:
        raise ValueError(f"unknown margin method {margin!r}; choose from {', '.join(METHODS)}")
    have = bt.early_rows()
    if not have.any():
        raise ValueError("no scored match has an earlier price, so there is no closing line value")
    resampler = resampler or WeekResampler(bt.weeks())
    earlier_odds = np.where(have[:, None], bt.early, 1.0)
    earlier_p = np.where(have[:, None], bt.early_market[margin], 0.5)
    close_p = bt.market[margin]
    edge = np.where(have[:, None], bt.models[model] * earlier_odds - 1.0, -np.inf)
    side = edge.argmax(axis=1)
    rows = np.flatnonzero(edge[np.arange(bt.n), side] > threshold)
    sides = side[rows]
    moved = close_p - earlier_p
    worth = close_p * (earlier_odds - 1.0) * (1.0 - commission) - (1.0 - close_p)
    band = _band(earlier_p)
    move_by_band = _band_means(band[have].ravel(), moved[have].ravel())
    worth_by_band = _band_means(band[have].ravel(), worth[have].ravel())
    counts = tuple(int(c) for c in np.bincount(sides, minlength=3))
    common = {
        "model": model,
        "margin": margin,
        "threshold": threshold,
        "commission": commission,
        "scored": bt.n,
        "matches": int(have.sum()),
        "bets": len(rows),
        "by_side": counts,
    }
    names = ("movement", "value")
    out = dict.fromkeys(
        [f"{name}{part}" for name in names for part in ("", "_baseline", "_low", "_high")],
        float("nan"),
    )
    if len(rows):
        chosen_band = band[rows, sides]
        got = {"movement": moved[rows, sides], "value": worth[rows, sides]}
        base = {"movement": move_by_band[chosen_band], "value": worth_by_band[chosen_band]}
        placed = np.zeros(bt.n)
        placed[rows] = 1.0
        for name in names:
            excess = np.zeros(bt.n)
            excess[rows] = got[name] - base[name]
            low, high = resampler.ratio_interval(excess, placed)
            out[name] = float(got[name].mean())
            out[f"{name}_baseline"] = float(base[name].mean())
            out[f"{name}_low"] = low
            out[f"{name}_high"] = high
    return Clv(**common, **out)


def clv_by_margin(
    bt: Backtest,
    model: str,
    threshold: float = 0.05,
    commission: float = 0.02,
    resampler: WeekResampler | None = None,
) -> dict[str, Clv]:
    """The same measure with each of the three ways of taking the margin out of the prices."""
    resampler = resampler or WeekResampler(bt.weeks())
    return {method: clv(bt, model, threshold, commission, method, resampler) for method in METHODS}
