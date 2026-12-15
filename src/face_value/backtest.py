"""A walk-forward back test: forecast each match using only what was known before it.

Matches are taken in date order. At the first match to be scored, every model is rebuilt from
scratch and shown only the matches played on earlier dates. It then forecasts every scored match
in the next `refit_days` days, and the cycle repeats. Results from the same day or later are
never in a model's history, however close the match is to the refit.

All matches go into the history, priced or not, so a model can learn from seasons that have no
closing price. Only matches that have a closing price (and enough history before them) are
scored, because the market is the benchmark.
"""

from __future__ import annotations

import datetime as dt
from bisect import bisect_left
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from itertools import pairwise

import numpy as np

from .data import Match
from .margin import METHODS, remove_margin
from .models import Model


@dataclass
class Backtest:
    """Everything scored: outcomes, the market's prices and each model's forecasts."""

    dates: list[dt.date]
    home: list[str]
    away: list[str]
    outcomes: np.ndarray  # (n,) 0 home, 1 draw, 2 away
    odds: np.ndarray  # (n, 3) decimal odds of the market, margin included
    market: dict[str, np.ndarray]  # margin method -> (n, 3) fair probabilities
    models: dict[str, np.ndarray]  # model name -> (n, 3) forecasts
    margin_method: str = "shin"
    history_at_start: int = 0  # matches before the first scored one
    refits: int = 0
    sources: Counter = field(default_factory=Counter)  # which price column was used, by match

    @property
    def n(self) -> int:
        return len(self.outcomes)

    @property
    def market_probs(self) -> np.ndarray:
        return self.market[self.margin_method]

    def weeks(self) -> np.ndarray:
        """A calendar week number for each match, used to resample matches in whole weeks."""
        return np.array([(d.toordinal() - 1) // 7 for d in self.dates])

    def subset(self, keep: np.ndarray) -> Backtest:
        """The same back test restricted to the rows where `keep` is true."""
        rows = np.flatnonzero(keep)
        return Backtest(
            dates=[self.dates[i] for i in rows],
            home=[self.home[i] for i in rows],
            away=[self.away[i] for i in rows],
            outcomes=self.outcomes[rows],
            odds=self.odds[rows],
            market={k: v[rows] for k, v in self.market.items()},
            models={k: v[rows] for k, v in self.models.items()},
            margin_method=self.margin_method,
            history_at_start=self.history_at_start,
            refits=self.refits,
            sources=Counter(),
        )


def walk_forward(
    matches: Sequence[Match],
    factories: dict[str, Callable[[], Model]],
    *,
    warmup: int = 760,
    refit_days: int = 14,
    margin_method: str = "shin",
) -> Backtest:
    """Forecast every priced match that has at least `warmup` earlier matches behind it.

    `matches` must be in date order. `factories` maps a name to a function that returns a new,
    unfitted model; a new model is made at every refit.
    """
    dates = [m.date for m in matches]
    if any(b < a for a, b in pairwise(dates)):
        raise ValueError("matches must be in date order")
    if refit_days < 1:
        raise ValueError("refit_days must be at least 1")
    scored = [
        i
        for i, m in enumerate(matches)
        if m.odds is not None and bisect_left(dates, m.date) >= warmup
    ]
    if not scored:
        raise ValueError(
            f"no priced match has {warmup} earlier matches behind it; lower the warm-up or load "
            "more seasons"
        )
    forecasts: dict[str, list[np.ndarray]] = {name: [] for name in factories}
    refits = 0
    position = 0
    while position < len(scored):
        start = matches[scored[position]].date
        end = start + dt.timedelta(days=refit_days)
        stop = position
        while stop < len(scored) and matches[scored[stop]].date < end:
            stop += 1
        history = matches[: bisect_left(dates, start)]
        fitted = {name: make() for name, make in factories.items()}
        for model in fitted.values():
            model.fit(history)
        for i in scored[position:stop]:
            for name, model in fitted.items():
                forecasts[name].append(model.predict(matches[i].home, matches[i].away))
        refits += 1
        position = stop
    chosen = [matches[i] for i in scored]
    odds = np.array([m.odds.as_tuple() for m in chosen if m.odds is not None], dtype=float)
    return Backtest(
        dates=[m.date for m in chosen],
        home=[m.home for m in chosen],
        away=[m.away for m in chosen],
        outcomes=np.array([m.result for m in chosen], dtype=int),
        odds=odds,
        market={method: remove_margin(odds, method) for method in METHODS},
        models={name: np.array(rows) for name, rows in forecasts.items()},
        margin_method=margin_method,
        history_at_start=bisect_left(dates, matches[scored[0]].date),
        refits=refits,
        sources=Counter(m.odds.source for m in chosen if m.odds is not None),
    )
