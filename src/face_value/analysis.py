"""Everything computed from one back test, gathered in one place for the report and the plots."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .backtest import Backtest
from .calibration import Reliability, reliability
from .edges import COMMISSIONS, THRESHOLDS, PnL, pnl_grid
from .scoring import (
    BEATS,
    HEADLINE,
    NEITHER,
    WORSE,
    Comparison,
    WeekResampler,
    compare_all,
    market_by_method,
    mean_scores,
)

MARKET = "closing line"


@dataclass
class Analysis:
    bt: Backtest
    comparisons: list[Comparison]
    scores: dict[str, dict[str, float]]  # "market" and every model -> metric -> mean score
    by_margin: dict[str, dict[str, float]]  # margin method -> metric -> the market's mean score
    calibration: list[Reliability]  # the closing line first, then each model
    grid: dict[str, list[PnL]]  # model -> every threshold and commission
    threshold: float  # the pre-chosen cell of the grid that is read as the result
    commission: float
    draws: int
    seed: int

    @property
    def models(self) -> list[str]:
        return list(self.bt.models)

    def comparison(self, model: str, metric: str) -> Comparison:
        return next(c for c in self.comparisons if c.model == model and c.metric == metric)

    def headline_pnl(self, model: str) -> PnL:
        return next(
            p
            for p in self.grid[model]
            if p.threshold == self.threshold and p.commission == self.commission
        )

    def verdict(self, model: str) -> str:
        """One plain sentence on whether a model beats the closing line."""
        said = {metric: self.comparison(model, metric).verdict for metric in HEADLINE}
        first, second = said.values()
        if first == second == BEATS:
            return f"{model} beats the closing line on Brier score and on log loss"
        if first == second == WORSE:
            return f"{model} is worse than the closing line on Brier score and on log loss"
        if first == second == NEITHER:
            return f"{model} cannot be told apart from the closing line on Brier score or log loss"
        words = {BEATS: "beats it", WORSE: "is worse", NEITHER: "is not different"}
        return (
            f"{model} is mixed against the closing line: Brier score {words[said['brier']]}, "
            f"log loss {words[said['log loss']]}"
        )

    def best_model(self) -> str:
        """The model with the lowest Brier score."""
        return min(self.models, key=lambda m: self.scores[m]["brier"])

    def smallest_visible_gap(self) -> float:
        """Half the width of the best model's Brier interval: the size of gap this run can see."""
        c = self.comparison(self.best_model(), "brier")
        return (c.high - c.low) / 2.0

    def any_beats(self) -> bool:
        return any(
            self.comparison(m, metric).verdict == BEATS for m in self.models for metric in HEADLINE
        )


def analyse(
    bt: Backtest,
    draws: int = 2000,
    seed: int = 0,
    threshold: float = 0.05,
    commission: float = 0.02,
    bins: int = 10,
) -> Analysis:
    thresholds = tuple(sorted({*THRESHOLDS, threshold}))
    commissions = tuple(sorted({*COMMISSIONS, commission}))
    resampler = WeekResampler(bt.weeks(), draws=draws, seed=seed)
    sources = {MARKET: bt.market_probs, **bt.models}
    return Analysis(
        bt=bt,
        comparisons=compare_all(bt, draws=draws, seed=seed),
        scores=mean_scores(bt),
        by_margin=market_by_method(bt),
        calibration=[
            reliability(name, np.asarray(p), bt.outcomes, bins=bins) for name, p in sources.items()
        ],
        grid={
            model: pnl_grid(bt, model, thresholds, commissions, resampler) for model in bt.models
        },
        threshold=threshold,
        commission=commission,
        draws=draws,
        seed=seed,
    )
