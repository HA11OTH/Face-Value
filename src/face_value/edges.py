"""Where a model disagrees with the market, and what betting on it would have returned.

For every match and every outcome the model's edge is its probability times the market's decimal
odds, minus one: the profit it expects on a one unit stake if its probabilities are right. The
rule here is the plainest one: back the single outcome with the largest edge in a match, if that
edge is above a threshold, with one unit, at the market's closing odds.

A winning stake pays `(odds - 1) * (1 - commission)`: commission is taken on net winnings, as an
exchange does. A losing stake loses one unit.

Two things make this a generous test and not a trading result. The closing price is the best
price there is, and nobody can take all of it at the close. And the odds used are the ones the
market quotes, margin included, so the model has to beat the margin as well as the market's
view. Read the profit as a measure of whether the model's disagreements carry information,
not as money.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import numpy as np

from .backtest import Backtest
from .scoring import WeekResampler

THRESHOLDS = (0.0, 0.02, 0.05, 0.10)
COMMISSIONS = (0.0, 0.02, 0.05)


@dataclass(frozen=True)
class Bets:
    rows: np.ndarray  # which match, as a position in the back test
    side: np.ndarray  # 0 home, 1 draw, 2 away
    odds: np.ndarray
    probability: np.ndarray  # what the model gave that side
    edge: np.ndarray  # probability * odds - 1
    won: np.ndarray  # bool


def edges(bt: Backtest, model: str) -> np.ndarray:
    """The model's edge on each side of each match, shape (n, 3)."""
    return bt.models[model] * bt.odds - 1.0


def flag(bt: Backtest, model: str, threshold: float) -> Bets:
    """The biggest edge in each match, where it is above `threshold`."""
    table = edges(bt, model)
    side = table.argmax(axis=1)
    best = table[np.arange(bt.n), side]
    rows = np.flatnonzero(best > threshold)
    side = side[rows]
    return Bets(
        rows=rows,
        side=side,
        odds=bt.odds[rows, side],
        probability=bt.models[model][rows, side],
        edge=best[rows],
        won=bt.outcomes[rows] == side,
    )


def profits(bets: Bets, commission: float) -> np.ndarray:
    """Profit on each one unit stake after commission on winnings."""
    return np.where(bets.won, (bets.odds - 1.0) * (1.0 - commission), -1.0)


@dataclass(frozen=True)
class PnL:
    model: str
    threshold: float
    commission: float
    bets: int
    profit: float  # in stakes
    roi: float  # profit per unit staked
    low: float
    high: float
    hit_rate: float
    mean_edge: float  # what the model expected to make per unit staked
    max_drawdown: float  # the largest fall from a peak, in stakes

    @property
    def profit_detected(self) -> bool:
        return bool(self.bets) and self.low > 0.0


def simulate_pnl(
    bt: Backtest,
    model: str,
    threshold: float,
    commission: float,
    resampler: WeekResampler | None = None,
) -> PnL:
    resampler = resampler or WeekResampler(bt.weeks())
    bets = flag(bt, model, threshold)
    if not len(bets.rows):
        nan = float("nan")
        return PnL(model, threshold, commission, 0, 0.0, nan, nan, nan, nan, nan, 0.0)
    won = profits(bets, commission)
    per_match = np.zeros(bt.n)
    placed = np.zeros(bt.n)
    per_match[bets.rows] = won
    placed[bets.rows] = 1.0
    low, high = resampler.ratio_interval(per_match, placed)
    path = np.cumsum(won)
    drawdown = float((np.maximum.accumulate(np.concatenate([[0.0], path]))[1:] - path).max())
    return PnL(
        model=model,
        threshold=threshold,
        commission=commission,
        bets=len(bets.rows),
        profit=float(won.sum()),
        roi=float(won.mean()),
        low=low,
        high=high,
        hit_rate=float(bets.won.mean()),
        mean_edge=float(bets.edge.mean()),
        max_drawdown=max(drawdown, 0.0),
    )


def pnl_grid(
    bt: Backtest,
    model: str,
    thresholds: tuple[float, ...] = THRESHOLDS,
    commissions: tuple[float, ...] = COMMISSIONS,
    resampler: WeekResampler | None = None,
) -> list[PnL]:
    resampler = resampler or WeekResampler(bt.weeks())
    return [
        simulate_pnl(bt, model, threshold, commission, resampler)
        for threshold in thresholds
        for commission in commissions
    ]


def profit_path(
    bt: Backtest, model: str, threshold: float, commission: float
) -> tuple[list[dt.date], np.ndarray]:
    """The date of each bet and the running total of profit after it, in stakes."""
    bets = flag(bt, model, threshold)
    return [bt.dates[i] for i in bets.rows], np.cumsum(profits(bets, commission))


def bet_rows(bt: Backtest, model: str, threshold: float, commission: float) -> list[dict]:
    """One record per flagged bet, for the table of edges a model would have taken."""
    bets = flag(bt, model, threshold)
    won = profits(bets, commission)
    names = ("home", "draw", "away")
    return [
        {
            "date": bt.dates[row].isoformat(),
            "home": bt.home[row],
            "away": bt.away[row],
            "model": model,
            "backed": names[side],
            "model_probability": float(prob),
            "market_probability": float(bt.market_probs[row, side]),
            "closing_odds": float(odd),
            "edge": float(edge),
            "happened": bool(hit),
            "profit": float(result),
        }
        for row, side, prob, odd, edge, hit, result in zip(
            bets.rows, bets.side, bets.probability, bets.odds, bets.edge, bets.won, won, strict=True
        )
    ]
