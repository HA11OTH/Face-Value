"""Everything computed from one back test, gathered in one place for the report and the plots."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .backtest import Backtest
from .calibration import Reliability, reliability
from .clv import Clv, clv_by_margin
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
    overall,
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
    by_season: dict[str, list[Comparison]] = field(default_factory=dict)  # season -> comparisons
    by_league: dict[str, list[Comparison]] = field(default_factory=dict)  # league -> comparisons
    # model -> margin method -> closing line value of the bets taken at the earlier price. Empty
    # when no scored match has an earlier price.
    clv: dict[str, dict[str, Clv]] = field(default_factory=dict)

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

    def headline_clv(self, model: str) -> Clv:
        return self.clv[model][self.bt.margin_method]

    def verdict(self, model: str) -> str:
        """One plain sentence on whether a model beats the closing line."""
        said = {metric: self.comparison(model, metric).verdict for metric in HEADLINE}
        kind = overall(said.values())
        if kind == BEATS:
            return f"{model} beats the closing line on Brier score and on log loss"
        if kind == WORSE:
            return f"{model} is worse than the closing line on Brier score and on log loss"
        if kind == NEITHER:
            return f"{model} cannot be told apart from the closing line on Brier score or log loss"
        words = {BEATS: "beats it", WORSE: "is worse", NEITHER: "is not different"}
        return (
            f"{model} is mixed against the closing line: Brier score {words[said['brier']]}, "
            f"log loss {words[said['log loss']]}"
        )

    def team_note(self, model: str) -> str:
        """What the interval that links a team's matches says about a claim of beating the line.

        It is a second look at a verdict of beats, so for any other verdict there is nothing to
        say. A claim is confirmed only where this interval is below zero on both scores too.
        """
        found = [self.comparison(model, metric) for metric in HEADLINE]
        if overall(c.verdict for c in found) != BEATS:
            return ""
        if any(math.isnan(c.team_low) for c in found):
            return (
                "The interval that links a team's matches could not be made for this sample, "
                "because its variance estimate was not above zero, so this is not a confirmed "
                "result."
            )
        if all(c.team_verdict == BEATS for c in found):
            return (
                "The interval that links a team's matches agrees: it is below zero on both "
                "scores too."
            )
        return (
            "The interval that links a team's matches does not agree: it is not below zero on "
            "both scores, so this is not a confirmed result."
        )

    def headline(self, model: str) -> str:
        """The verdict as a sentence, with what the team interval says if it beats the line."""
        return " ".join(part for part in (f"{self.verdict(model)}.", self.team_note(model)) if part)

    def groups_where_better(
        self, model: str, groups: dict[str, list[Comparison]]
    ) -> tuple[int, int]:
        """In how many groups the model's mean score was below the closing line's on both scores.

        This is about the sign of the difference only. Whether it is more than luck is the
        interval's business, and a single season has few matches to say so.
        """
        better = 0
        for comparisons in groups.values():
            gaps = [c.difference for c in comparisons if c.model == model and c.metric in HEADLINE]
            better += bool(gaps) and all(g < 0.0 for g in gaps)
        return better, len(groups)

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
    breakdown: bool = False,
) -> Analysis:
    """Everything the report needs. `breakdown` adds the comparison within each group."""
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
        by_season=_within(bt, bt.season_labels(), draws, seed) if breakdown else {},
        by_league=_within(bt, bt.league_labels(), draws, seed) if breakdown else {},
        clv={
            model: clv_by_margin(bt, model, threshold, commission, resampler) for model in bt.models
        }
        if bt.has_early
        else {},
    )


def _within(bt: Backtest, labels: list[str], draws: int, seed: int) -> dict[str, list[Comparison]]:
    """The comparison to the closing line inside each group. Nothing if there is one group."""
    groups = sorted(set(labels))
    if len(groups) < 2:
        return {}
    return {
        group: compare_all(
            bt.subset(np.array([label == group for label in labels])), draws=draws, seed=seed
        )
        for group in groups
    }
